"""Both-independent answers: SQL + document paths (sequential; merged response)."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from dual_route import split_both_question


def _sql_part(question: str, *, parent_request_id: str) -> dict:
    import aurix_core as core

    from question_sql_normalize import normalize_question_for_sql

    sql_q, _ = split_both_question(question)
    sql_q = normalize_question_for_sql(sql_q)
    return core._get_final_answer_impl(
        sql_q,
        both_nested=True,
        both_leg="sql",
        safety_parent_request_id=parent_request_id,
    )


def _semantic_part(question: str, *, parent_request_id: str) -> dict:
    import aurix_core as core

    _, doc_q = split_both_question(question)
    sem_q = doc_q if doc_q != question else question
    return core._get_final_answer_impl(
        sem_q,
        both_nested=True,
        both_leg="semantic",
        safety_parent_request_id=parent_request_id,
    )


_SQL_FAIL_MARKERS = (
    "couldn't pin down exact numbers",
    "could not pin down exact numbers",
    "i couldn't find",
    "no matching rows",
    "couldn't find any matching rows",
    "entity not found",
    "rephrase or add a bit more detail",
)


def _sql_answer_is_failure(text: str) -> bool:
    """Cycle 83: honest/exit stubs are not real SQL metrics."""
    t = (text or "").strip().lower()
    if not t:
        return True
    if any(m in t for m in _SQL_FAIL_MARKERS):
        return True
    # Pure "Did you mean" with no metric body after it.
    if t.startswith("did you mean") or t.startswith("_did you mean"):
        body = re.sub(r"(?is)_?did you mean:.*?_\s*", "", text or "").strip()
        if not body or any(m in body.lower() for m in _SQL_FAIL_MARKERS):
            return True
    return False


def _soft_db_failure_note(sql_resp: dict) -> str:
    """
    Cycle 85: when SQL leg fails but docs succeed, keep a short Database Insights
    note so Combined is not docs-only silence.
    """
    searched = sql_resp.get("searched_tables")
    if not isinstance(searched, list):
        searched = []
        # Exit / nested payloads sometimes stash under final_answer extras.
        fa = sql_resp.get("final_answer")
        if isinstance(fa, dict) and isinstance(fa.get("searched_tables"), list):
            searched = fa.get("searched_tables") or []
    checked = [str(t).strip() for t in searched if str(t).strip()]
    base = (
        "I couldn't find matching numbers for that in the database."
    )
    if not checked:
        return base
    shown = ", ".join(checked[:4])
    return (
        f"{base} "
        f"(Checked: {shown}"
        + ("…" if len(checked) > 4 else "")
        + ".)"
    )


def _extract_sql_metric(sql_resp: dict, *, allow_soft_failure: bool = False) -> str:
    sql_fa = sql_resp.get("final_answer") or {}
    raw = (sql_fa.get("query_answer") or sql_resp.get("query_answer") or "").strip()
    if _sql_answer_is_failure(raw):
        if allow_soft_failure:
            return _soft_db_failure_note(sql_resp)
        return ""
    return raw


def _extract_document_answer(sem_resp: dict) -> str:
    """Prefer llm_answer; fall back when semantic leg mis-routed through SQL template."""
    import re

    sem_fa = sem_resp.get("final_answer") or {}
    for key in ("llm_answer", "Inference", "Reasoning"):
        text = (sem_fa.get(key) or sem_resp.get(key) or "").strip()
        if not text:
            continue
        if key == "Reasoning" and text.lower().startswith("both-independent"):
            continue
        if len(text) >= 8:
            return text
    qa = (sem_fa.get("query_answer") or sem_resp.get("query_answer") or "").strip()
    if qa and not re.fullmatch(r"[\d.,\s]+", qa):
        return qa
    return (sem_fa.get("llm_answer") or sem_resp.get("llm_answer") or "").strip()


def _note_conflicting_doc_windows(text: str) -> str:
    """Flag when corpus has multiple reporting windows (no threshold change)."""
    t = (text or "").strip()
    if not t:
        return t
    low = t.lower()
    if ("7 days" in low or "7 day" in low) and ("48 hour" in low):
        note = (
            "\n\n---\n"
            "*Policy note: Source docs mention more than one reporting window "
            "(e.g. 7 days vs 48 hours). Use the term that matches your contract "
            "or product line.*"
        )
        if note not in t:
            t = t + note
    return t


def _docs_leg_is_empty(text: str) -> bool:
    """Cycle 77: hide empty/not-enough-info doc sections from Combined UI."""
    t = (text or "").strip().lower()
    if not t:
        return True
    markers = (
        "do not have enough information",
        "don't have enough information",
        "not enough information",
        "no relevant documents",
        "could not find enough information",
        "i don't know",
    )
    return any(m in t for m in markers)


def merge_both_responses(question: str, sql_resp: dict, sem_resp: dict) -> dict:
    l_ans = _note_conflicting_doc_windows(_extract_document_answer(sem_resp))
    if _docs_leg_is_empty(l_ans):
        l_ans = ""
    # Cycle 85: with docs present, keep soft DB note instead of blanking SQL fail.
    q_ans = _extract_sql_metric(sql_resp, allow_soft_failure=bool(l_ans))
    from API_unified import MERGE_NODE_ENABLED
    from merge_node import DbOutput, DocsOutput, synthesize

    trace_id = None
    try:
        from jev_trace import snapshot

        trace_id = str(snapshot().get("request_id") or "")
    except Exception:  # noqa: BLE001
        pass

    if MERGE_NODE_ENABLED:
        mr = synthesize(
            question,
            DbOutput(text=q_ans, sql=sql_resp.get("query"), metadata={}),
            DocsOutput(text=l_ans, passages=[]),
            trace_id=trace_id,
        )
        q_ans = mr.query_answer or q_ans
        l_ans = mr.final_text if mr.merge_strategy == "llm_synthesis" else l_ans
        if _docs_leg_is_empty(str(l_ans or "")):
            l_ans = ""
        if mr.merge_strategy == "llm_synthesis" and l_ans:
            sections = [
                {
                    "kind": "merged",
                    "title": "Answer",
                    "body": mr.final_text,
                }
            ]
            reasoning = f"Both-independent: merge_node ({mr.merge_strategy})"
        else:
            sections = []
            if q_ans:
                sections.append({"kind": "sql", "title": "Database answer", "body": q_ans})
            if l_ans:
                sections.append({"kind": "doc", "title": "Documentation & policy", "body": l_ans})
            reasoning = f"Both-independent: merge_node ({mr.merge_strategy})"
        merged_extra = {
            "merge_strategy": mr.merge_strategy,
            "merge_grounded": mr.grounded,
            "merge_confidence": mr.confidence,
        }
    else:
        sections = []
        if q_ans:
            sections.append({"kind": "sql", "title": "Database answer", "body": q_ans})
        if l_ans:
            sections.append({"kind": "doc", "title": "Documentation & policy", "body": l_ans})
        reasoning = "Both-independent: SQL aggregate + document retrieval"
        merged_extra = {}

    llm_out = l_ans
    if merged_extra.get("merge_strategy") == "llm_synthesis":
        llm_out = sections[0]["body"] if sections and sections[0].get("kind") == "merged" else l_ans

    from response_ui import TYPE_COMBINED

    merged = {
        "initial_question": question,
        "analysis_type": "Both-independent",
        "response_type": TYPE_COMBINED,
        "query_answer": q_ans,
        "llm_answer": llm_out,
        "final_answer": {"query_answer": q_ans, "llm_answer": llm_out},
        "both_sections": sections,
        "Reasoning": reasoning,
        "both_sql_trace": sql_resp.get("jev_trace"),
        "both_semantic_trace": sem_resp.get("jev_trace"),
        **merged_extra,
    }
    for key in ("query", "database_name", "executed_sqls"):
        if sql_resp.get(key) is not None:
            merged[key] = sql_resp.get(key)
    lat_sql = (sql_resp.get("jev_trace") or {}).get("latency") or {}
    lat_sem = (sem_resp.get("jev_trace") or {}).get("latency") or {}
    merged["jev_trace"] = {
        "latency": {
            "total_ms": (lat_sql.get("total_ms") or 0) + (lat_sem.get("total_ms") or 0),
            "both_parallel": False,
            "sql_total_ms": lat_sql.get("total_ms"),
            "semantic_total_ms": lat_sem.get("total_ms"),
        },
        "analysis_type": "Both-independent",
    }
    return merged


def both_independent_answer(
    question: str,
    *,
    parallel: bool = True,
    parent_request_id: str | None = None,
) -> dict:
    """Run SQL and semantic pipelines; default parallel with isolated get_final_answer calls."""
    import os

    if parent_request_id is None:
        from jev_trace import snapshot

        parent_request_id = str(snapshot().get("request_id") or "")

    try:
        from jev_trace import trace_stdout

        trace_stdout(
            f"Both-independent: sql+semantic legs (parallel={parallel})"
        )
    except Exception:  # noqa: BLE001
        pass

    if os.environ.get("AURIX_BOTH_STUB") == "1":
        return merge_both_responses(
            question,
            {
                "final_answer": {"query_answer": "stub-sql", "llm_answer": "stub"},
                "jev_trace": {"latency": {"total_ms": 1}},
            },
            {
                "final_answer": {"query_answer": "", "llm_answer": "stub-doc"},
                "jev_trace": {"latency": {"total_ms": 1}},
            },
        )
    if not parallel:
        sql_resp = _sql_part(question, parent_request_id=parent_request_id)
        sem_resp = _semantic_part(question, parent_request_id=parent_request_id)
        return merge_both_responses(question, sql_resp, sem_resp)

    from concurrent.futures import FIRST_COMPLETED, wait

    from jev_trace import emit_partial_answer, trace_stdout
    from response_ui import (
        PARTIAL_DOCS_NOTE,
        PARTIAL_SQL_NOTE,
        TYPE_COMBINED,
        TYPE_DOCUMENTS,
    )

    sql_resp = None
    sem_resp = None
    with ThreadPoolExecutor(max_workers=2) as pool:
        fut_sql = pool.submit(_sql_part, question, parent_request_id=parent_request_id)
        fut_sem = pool.submit(_semantic_part, question, parent_request_id=parent_request_id)
        pending = {fut_sql, fut_sem}
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for fut in done:
                if fut is fut_sql:
                    sql_resp = fut.result()
                    sql_body = _extract_sql_metric(sql_resp)
                    if sql_body and fut_sem in pending:
                        trace_stdout("Both-independent: SQL ready; yielding partial UI while docs continue")
                        emit_partial_answer(
                            {
                                "query_answer": f"{sql_body}\n\n{PARTIAL_DOCS_NOTE}",
                                "response_type": TYPE_COMBINED,
                                "docs_pending": True,
                                "analysis_type": "Both-independent",
                            }
                        )
                else:
                    sem_resp = fut.result()
                    doc_body = _extract_document_answer(sem_resp)
                    if doc_body and fut_sql in pending:
                        trace_stdout(
                            "Both-independent: docs ready; yielding partial UI while SQL continues"
                        )
                        emit_partial_answer(
                            {
                                "llm_answer": f"{doc_body}\n\n{PARTIAL_SQL_NOTE}",
                                "query_answer": "",
                                "response_type": TYPE_DOCUMENTS,
                                "sql_pending": True,
                                "analysis_type": "Both-independent",
                            }
                        )
        sql_resp = sql_resp if sql_resp is not None else fut_sql.result()
        sem_resp = sem_resp if sem_resp is not None else fut_sem.result()
    out = merge_both_responses(question, sql_resp, sem_resp)
    lat = dict(out.get("jev_trace", {}).get("latency") or {})
    lat["both_parallel"] = True
    sql_lat = (sql_resp.get("jev_trace") or {}).get("latency") or {}
    sem_lat = (sem_resp.get("jev_trace") or {}).get("latency") or {}
    lat["sql_total_ms"] = sql_lat.get("total_ms")
    lat["semantic_total_ms"] = sem_lat.get("total_ms")
    from jev_trace import recompute_latency_from_timeline

    merged_tl = list(sql_lat.get("timeline") or []) + list(sem_lat.get("timeline") or [])
    if merged_tl:
        merged_tl.sort(key=lambda s: float(s.get("t_ms") or 0))
        lat.update(recompute_latency_from_timeline(merged_tl))
        lat["timeline"] = merged_tl
    out.setdefault("jev_trace", {})["latency"] = lat
    return out
"""The two answer branches of the diagram.

database:  Sql_Generator -> SQL valid? (repair once) -> Sql_tool -> rows? (template) -> Insight_Generator
documents: retriever (S10 mode) -> llm_answer_maker (streamed) -> grounded? (regenerate, then passages)

Each branch reports through `emit(Event)` and returns a plain dict; the orchestrator merges them.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, Callable

from agents import answer_maker, grounding, insight_generator
from agents.answer_format import _ID_COL, user_safe_error
from agents.retriever import choose_mode_by_code, retrieve_docs
from agents.sql_generator import generate_sql
from agents.sql_validator import id_tokens_raw, known_column_values, validate_sql
from core.models import Event
from core.status import Status
from core.trace import RequestDeadlineExceeded, get_trace, remaining_request_s, require_request_time
from integrations.jev import get_jev
from integrations.llm import llm_timeline_detail
from integrations.sql_pool import aexecute_readonly

log = logging.getLogger("aurix.flows")
Emit = Callable[[Event], None]

SINGLE_TABLE_HINT = (
    " | The previous SQL failed. Use a single table if one table already has the needed columns; "
    "never join columns of different types (number vs text); join only on an exact allowed_joins pair."
)
_CONVERSION_ERRORS = ("8114", "(245)", "22018", "conversion failed", "error converting")


def norm_sql(sql: str) -> str:
    return " ".join((sql or "").lower().replace("[", "").replace("]", "").split()).rstrip(";")


def _budget(default_s: float) -> float:
    left = remaining_request_s()
    return default_s if left is None else max(0.05, min(default_s, left))


# =============================================================================== database branch
def _gen_step(label: str, gen: dict[str, Any], dataset_id: str, ms: float) -> None:
    agent = "Sql_Generator_repair" if "repair" in label else "Sql_Generator"
    usage = llm_timeline_detail(agent)
    tr = get_trace()
    if gen.get("cannot_answer_from_tables"):
        tr.step(label, "NO TABLE ANSWER", "tables cannot answer -> documents" + (f" | {usage}" if usage else ""), ms)
        return
    v = gen.get("_validate") or {}
    ok = v.get("ok", True) and gen.get("sql")
    why = "" if ok else f"{v.get('message') or 'empty sql'} | "
    tr.step(label, "SQL ok" if ok else "SQL invalid",
            f"[{dataset_id}] {why}{usage + ' | ' if usage else ''}{gen.get('sql') or ''}", ms)


async def _generate(kb, question: str, dataset_id: str, label: str, **kw: Any) -> dict[str, Any]:
    require_request_time(label)
    t0 = time.perf_counter()
    gen = await asyncio.to_thread(generate_sql, kb, question, dataset_id, settings=kb.settings, **kw)
    _gen_step(label, gen, dataset_id, (time.perf_counter() - t0) * 1000)
    return gen


async def _execute(sql: str, label: str, timeout_s: float) -> list[dict[str, Any]]:
    tr = get_trace()
    require_request_time(label)
    t0 = time.perf_counter()
    try:
        rows = await aexecute_readonly(sql, timeout_s=timeout_s)
    except Exception as exc:
        tr.step(label, "SQL ERROR", str(exc)[:160], (time.perf_counter() - t0) * 1000)
        raise
    timing = next((e for e in reversed(tr.events) if e.get("name") == "db_timing"), {})
    tr.step(label, f"{len(rows)} row(s)",
            f"connect {float(timing.get('connect_ms') or 0) / 1000:.2f}s query {float(timing.get('query_ms') or 0) / 1000:.2f}s",
            (time.perf_counter() - t0) * 1000)
    return rows


def _no_match_for_ids(question: str, sql: str, dataset_id: str) -> dict[str, Any] | None:
    ids = id_tokens_raw(question)
    if not ids:
        return None
    return {"status": Status.NO_ROWS, "answer": f"No matching record for {', '.join(ids)}.", "sql": sql,
            "dataset": dataset_id}


def absent_note(kb, absent: list[dict[str, str]]) -> str:
    """Plain statement that a value the user named is not in the database, and what the column holds."""
    lines = []
    for a in absent:
        vals = known_column_values(kb, a["table"], a["column"])
        have = f" Values it has: {', '.join(vals)}." if vals else ""
        lines.append(f"**{a['value']}** is not in the database: `{a['table']}.{a['column']}` has no such value.{have}")
    return "\n".join(lines)


def _absent_answer(kb, absent: list[dict[str, str]], sql: str, dataset_id: str, out: dict[str, Any],
                   docs_sub: str, emit: Emit) -> dict[str, Any]:
    note = absent_note(kb, absent)
    get_trace().step("Answer builder (code)", Status.NO_ROWS.value, "requested value not in the database")
    emit(Event(type="table", section="database", text=note, data={"row_count": 0, "status": Status.NO_ROWS.value}))
    return {**out, "status": Status.NO_ROWS, "answer": note, "sql": sql, "row_count": 0, "docs_subquestion": docs_sub}


_HAS_VALUE = re.compile(r"\d|'[^']+'|\"[^\"]+\"")
_ASKS_FOR_ONE = r"(?:for|of|with|where|whose|by\s+a|given|specific|particular|this|that|a|an|the|one)"


def _col_phrases(col: str) -> set[str]:
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", col).replace("_", " ").lower().strip()
    return {col.lower(), spaced}


def missing_value_column(kb, dataset_id: str, question: str) -> str | None:
    """The question names an identifier column but gives no value for it ("orders for customer_id").
    Code-only, before any LLM call: such a question cannot be answered, only asked back."""
    q = " ".join((question or "").lower().split())
    if not q or _HAS_VALUE.search(question or ""):
        return None
    for t in kb.tables_for_dataset(dataset_id):
        for col in kb.columns_for_table(str(t["schema"]), str(t["name"])):
            if not _ID_COL.search(col):
                continue
            for ph in _col_phrases(col):
                if re.search(rf"\b{_ASKS_FOR_ONE}\s+(?:(?:a|an|the|given|specific|particular)\s+)?"
                             rf"{re.escape(ph)}\s*[?.!]*$", q):
                    return col
    return None


def _needs_value_answer(kb, dataset_id: str, question: str, column: str | None, out: dict[str, Any],
                        docs_sub: str, emit: Emit, sql: str = "") -> dict[str, Any]:
    from agents.sql_validator import known_column_values

    if not column:  # the SQL's own parameter name (@customer_id) says what is missing
        m = re.search(r"[@:]([A-Za-z_]\w*)", sql or "")
        column = m.group(1) if m else None
    col = column or "value"
    example = ""
    if column:
        for t in kb.tables_for_dataset(dataset_id):
            vals = known_column_values(kb, f"{t['schema']}.{t['name']}", column, limit=1)
            if vals:
                example = vals[0]
                break
    nice = col.replace("_", " ")
    ask = f"Which {nice}? Type the {nice} you want" + (f" (for example **{example}**)." if example else ".")
    get_trace().step("Answer builder (code)", Status.CLARIFY.value, f"question gives no {col}")
    emit(Event(type="clarify", text=ask, data={"options": []}))
    return {**out, "status": Status.CLARIFY, "answer": ask, "clarify_question": ask, "sql": sql,
            "needs_value": {"column": col, "dataset": dataset_id, "question": question}, "docs_subquestion": docs_sub}


async def run_database(kb, question: str, dataset_id: str, *, stripped: str | None, emit: Emit,
                       dataset_label: str | None = None, with_insight: bool = True) -> dict[str, Any]:
    """Returns {status, answer, sql, dataset, rows, plan, docs_subquestion, cannot_answer_from_tables, insight}."""
    settings = kb.settings
    fq = stripped or question
    emit(Event(type="status", text="Writing the SQL query…"))
    out: dict[str, Any] = {"dataset": dataset_id, "docs_subquestion": "", "insight": ""}

    missing = missing_value_column(kb, dataset_id, question)
    if missing:
        return _needs_value_answer(kb, dataset_id, question, missing, out, "", emit)

    gen = await _generate(kb, question, dataset_id, "Sql_Generator (LLM)", filter_question=fq)
    docs_sub = str(gen.get("docs_subquestion") or "").strip()
    if gen.get("needs_clarification"):
        gen = await _generate(kb, question, dataset_id, "Sql_Generator (LLM)", force=True,
                              repair_error="dataset bound; write SQL", filter_question=fq)
        docs_sub = str(gen.get("docs_subquestion") or docs_sub).strip()
    if gen.get("cannot_answer_from_tables"):
        return {**out, "status": Status.OK, "answer": "", "cannot_answer_from_tables": True, "docs_subquestion": docs_sub}

    sql = str(gen.get("sql") or "")
    plan = gen.get("plan") if isinstance(gen.get("plan"), dict) else {}
    value_hits = gen.get("_value_hits") or kb.value_resolve(fq, dataset_id)

    # ---- a value the user named is not in the database: say so (never an error, never a guess)
    absent: list[dict[str, str]] = []
    v0 = gen.get("_validate") or {}
    if gen.get("_invalid") and v0.get("error_class") == "needs_value":
        return _needs_value_answer(kb, dataset_id, question, None, out, docs_sub, emit, sql)
    if gen.get("_invalid") and v0.get("error_class") == "value_absent":
        absent = list(v0.get("absent") or [])
        kept = list(v0.get("kept") or [])
        if not kept:
            return _absent_answer(kb, absent, sql, dataset_id, out, docs_sub, emit)
        emit(Event(type="status", text="Repairing the SQL query…"))
        gone = ", ".join(f"'{a['value']}'" for a in absent)
        gen2 = await _generate(
            kb, question, dataset_id, "Sql_Generator repair", force=True, filter_question=fq, prior_sql=sql,
            repair_error=(f"These values do not exist in the database: {gone}. Remove only them from the filter. "
                          f"Keep the filter on {', '.join(repr(k) for k in kept)} exactly as it is."))
        sql2 = str(gen2.get("sql") or "")
        low = sql2.lower()
        if (gen2.get("_invalid") or not sql2 or any(a["value"].lower() in low for a in absent)
                or not all(k.lower() in low for k in kept)):
            return _absent_answer(kb, absent, sql, dataset_id, out, docs_sub, emit)
        gen, sql = gen2, sql2
        plan = gen2.get("plan") if isinstance(gen2.get("plan"), dict) else plan

    # ---- SQL valid? (code check) -> repair once via Sql_Generator
    if gen.get("_invalid") or not sql:
        msg = str((gen.get("_validate") or {}).get("message") or "invalid sql")
        cols = gen.get("_column_lists") or {}
        if cols:
            msg += " | real columns: " + json.dumps(cols, ensure_ascii=False)[:4000]
        emit(Event(type="status", text="Repairing the SQL query…"))
        gen2 = await _generate(kb, question, dataset_id, "Sql_Generator repair", repair_error=msg,
                               prior_sql=sql, force=True, filter_question=fq)
        docs_sub = str(gen2.get("docs_subquestion") or docs_sub).strip()
        if gen2.get("cannot_answer_from_tables"):
            return {**out, "status": Status.OK, "answer": "", "cannot_answer_from_tables": True, "docs_subquestion": docs_sub}
        sql = str(gen2.get("sql") or sql)
        plan = gen2.get("plan") if isinstance(gen2.get("plan"), dict) else plan
        value_hits = gen2.get("_value_hits") or value_hits
        vr = await asyncio.to_thread(validate_sql, sql, kb, dataset_id, question=fq, value_hits=value_hits)
        if not vr.ok and vr.error_class == "needs_value":
            return _needs_value_answer(kb, dataset_id, question, None, out, docs_sub, emit, sql)
        if not vr.ok and vr.error_class == "value_absent" and not vr.kept:
            return _absent_answer(kb, list(vr.absent), sql, dataset_id, out, docs_sub, emit)
        if not vr.ok or not sql:
            log.warning("sql validation failed after repair: %s", vr.message)
            return {**out, "status": Status.ERROR, "answer": user_safe_error("error"), "sql": sql, "docs_subquestion": docs_sub}

    # ---- Sql_tool (pooled, read-only)
    emit(Event(type="status", text="Running the query…"))
    try:
        rows = await _execute(sql, "Sql_tool (DB read-only)", _budget(settings.sql_timeout_s))
    except RequestDeadlineExceeded:
        raise
    except Exception as exc:  # noqa: BLE001
        if any(s in str(exc).lower() for s in _CONVERSION_ERRORS):
            nm = _no_match_for_ids(question, sql, dataset_id)
            if nm:
                return {**out, **nm, "docs_subquestion": docs_sub}
        log.warning("sql exec failed: %s: %s", type(exc).__name__, exc)
        emit(Event(type="status", text="Repairing the SQL query…"))
        repair = f"{type(exc).__name__}: {exc}" + SINGLE_TABLE_HINT
        gen2 = await _generate(kb, question, dataset_id, "Sql_Generator repair", repair_error=repair,
                               prior_sql=sql, force=True, filter_question=fq)
        if norm_sql(str(gen2.get("sql") or "")) == norm_sql(sql):
            gen2 = await _generate(kb, question, dataset_id, "Sql_Generator repair 2",
                                   repair_error=f"Your repair returned the identical failing SQL. Error: {exc}" + SINGLE_TABLE_HINT,
                                   prior_sql=sql, force=True, filter_question=fq)
            if norm_sql(str(gen2.get("sql") or "")) == norm_sql(sql):
                return {**out, "status": Status.ERROR, "answer": user_safe_error("error"), "sql": sql, "docs_subquestion": docs_sub}
        docs_sub = str(gen2.get("docs_subquestion") or docs_sub).strip()
        sql2 = str(gen2.get("sql") or "")
        plan = gen2.get("plan") if isinstance(gen2.get("plan"), dict) else plan
        value_hits = gen2.get("_value_hits") or value_hits
        vr = await asyncio.to_thread(validate_sql, sql2, kb, dataset_id, question=fq, value_hits=value_hits)
        if not vr.ok or not sql2:
            return {**out, "status": Status.ERROR, "answer": user_safe_error("error"), "sql": sql, "docs_subquestion": docs_sub}
        try:
            rows = await _execute(sql2, "Sql_tool retry", _budget(settings.sql_timeout_s))
            sql = sql2
        except RequestDeadlineExceeded:
            raise
        except Exception as exc2:  # noqa: BLE001
            if any(s in str(exc2).lower() for s in _CONVERSION_ERRORS):
                nm = _no_match_for_ids(question, sql2, dataset_id)
                if nm:
                    return {**out, **nm, "docs_subquestion": docs_sub}
            log.warning("sql exec retry failed: %s: %s", type(exc2).__name__, exc2)
            return {**out, "status": Status.ERROR, "answer": user_safe_error("error"), "sql": sql2, "docs_subquestion": docs_sub}

    # ---- rows? -> template ; else deterministic answer, then streamed insight
    status, text = await asyncio.to_thread(
        insight_generator.deterministic_answer, rows, plan, question, sql=sql,
        known_unit=kb.currency_for(dataset_id), settings=settings, dataset_label=dataset_label,
    )
    answer_only = text
    if absent:
        text = absent_note(kb, absent) + "\n\n" + text  # the part we could answer, after the part we could not
    src = insight_generator.source_line(sql, dataset_label)
    if src and status in (Status.OK, Status.NO_ROWS):
        text = f"{text}\n\n{src}"
    get_trace().step("Answer builder (code)", status.value, "template from rows + grounding check")
    emit(Event(type="sql", section="database", text=sql, data={"dataset": dataset_id}))
    emit(Event(type="table", section="database", text=text, data={"row_count": len(rows), "status": status.value}))
    result = {**out, "status": status, "answer": text, "sql": sql, "rows": rows, "plan": plan,
              "row_count": len(rows), "docs_subquestion": docs_sub}
    # one row is already the whole story (the direct answer); an insight would only repeat it
    if with_insight and settings.insight_enabled and status is Status.OK and len(rows) > 1:
        result["insight"] = await stream_insight_section(question, rows, answer_only, emit,
                                                         timeout_s=_budget(settings.llm_timeout_s))
    return result


async def stream_insight_section(question: str, rows: list[dict[str, Any]], answer_text: str, emit: Emit,
                                 *, timeout_s: float) -> str:
    final = ""
    async for kind, text in insight_generator.stream_insight(question, rows, answer_text, timeout_s=timeout_s):
        if kind == "token":
            emit(Event(type="token", section="insight", text=text))
        elif kind == "final":
            final = text
        elif kind == "replace":
            final = text
            emit(Event(type="replace", section="insight", text=text))
        else:  # drop
            emit(Event(type="replace", section="insight", text=""))
    return final


# =============================================================================== documents branch
async def pick_mode(question: str, settings) -> tuple[str, str]:
    """JEV S10 picks the retrieval strategy; code default when off/slow/unavailable."""
    default = choose_mode_by_code(question)
    if not settings.jev_s10_enabled:
        return default, "code"
    try:
        res = await asyncio.wait_for(get_jev().retrieval_mode(question, timeout_s=settings.retrieval_mode_wait_s),
                                     timeout=settings.retrieval_mode_wait_s + 0.2)
    except Exception:  # noqa: BLE001
        return default, "code (S10 timeout)"
    choice = str(res.get("choice") or "").strip().lower()
    confidence = float(res.get("confidence") or 0)
    if choice in {"vector", "hybrid", "keyword"} and confidence >= 0.5:
        return choice, f"JEV S10 {confidence:.2f}"
    if choice in {"vector", "hybrid", "keyword"}:
        return default, f"code (S10 {choice} only {confidence:.2f})"
    return default, f"code (S10 {res.get('failure') or 'no choice'})"


async def retrieve(kb, question: str, vector_task: asyncio.Task | None = None) -> tuple[float, list[dict], str]:
    """retriever: embedding (shared with the cache) + S10 mode, then ranked chunks."""
    settings = kb.settings
    t0 = time.perf_counter()
    mode_task = asyncio.create_task(pick_mode(question, settings))
    if vector_task is not None:
        try:
            await asyncio.shield(vector_task)
        except Exception:  # noqa: BLE001 - retrieval embeds itself (or falls back to keywords)
            pass
    mode, why = await mode_task
    if settings.graphrag_lancedb_uri and mode == "vector":
        mode = "graph"
    score, chunks = await asyncio.to_thread(retrieve_docs, kb, question, top=settings.docs_top_k, mode=mode)
    top_src = chunks[0].get("source") if chunks else "-"
    get_trace().step("Docs retriever", f"score {score:.3f}", f"mode {mode} ({why}) | top source: {top_src}",
                     (time.perf_counter() - t0) * 1000)
    return score, chunks, mode


async def run_documents(kb, question: str, chunks: list[dict[str, Any]], score: float, *, emit: Emit,
                        section: str = "documents", min_score: float | None = None) -> dict[str, Any]:
    """Returns {answer, sources, verdict, s13_rejected}. Empty answer => nothing grounded to say."""
    settings = kb.settings
    out: dict[str, Any] = {"answer": "", "sources": [], "verdict": None, "s13_rejected": False, "docs_score": score}
    if not chunks or (min_score is not None and score < min_score):
        get_trace().mark("docs_empty", score=score)
        return out
    tr = get_trace()
    emit(Event(type="status", text="Reading the documents…"))
    t0 = time.perf_counter()
    raw = ""
    streamed = settings.stream_unverified
    try:
        async for delta in answer_maker.stream_answer(question, chunks, timeout_s=_budget(settings.llm_timeout_s)):
            raw += delta
            if streamed and not raw.lstrip().upper().startswith(answer_maker.NOT_FOUND[:3]):
                emit(Event(type="token", section=section, text=delta))
    except Exception as exc:  # noqa: BLE001
        tr.step("llm_answer_maker (LLM)", "ERROR", type(exc).__name__, (time.perf_counter() - t0) * 1000)
        emit(Event(type="replace", section=section, text=""))
        return out
    answer, sources = answer_maker.split_sources(raw, chunks)
    usage = llm_timeline_detail("llm_answer_maker")
    tr.step("llm_answer_maker (LLM)", "answer" if answer else "no answer",
            " | ".join(p for p in (usage, ", ".join(sources[:3])) if p), (time.perf_counter() - t0) * 1000)
    threshold = float(settings.docs_score_threshold or settings.glossary_cosine_threshold)
    if not answer and score >= threshold:
        # The passages look relevant but the streamed pass found nothing: one second opinion with the
        # proven JSON prompt before giving up (it is still verified below like any other answer).
        t1 = time.perf_counter()
        try:
            answer, sources = await answer_maker.answer_json(question, chunks, timeout_s=_budget(settings.llm_timeout_s))
        except Exception:  # noqa: BLE001
            answer, sources = "", []
        tr.step("llm_answer_maker (JSON retry)", "answer" if answer else "no answer", ", ".join(sources[:3]),
                (time.perf_counter() - t1) * 1000)
    if not answer:
        emit(Event(type="replace", section=section, text=""))
        return out
    emit(Event(type="status", text="Checking the answer against the sources…"))
    verdict = await grounding.verify_docs_answer(question, answer, chunks, sources, timeout_s=_budget(settings.safety_timeout_s))
    if not verdict.grounded and verdict.available:
        out["s13_rejected"] = True
        emit(Event(type="status", text="Rewriting the answer from the sources…"))
        t1 = time.perf_counter()
        try:
            answer2, sources2 = await answer_maker.regenerate(question, chunks, verdict.reason,
                                                              timeout_s=_budget(settings.llm_timeout_s))
        except Exception:  # noqa: BLE001
            answer2, sources2 = "", []
        tr.step("llm_answer_maker regenerate", "answer" if answer2 else "no answer", "", (time.perf_counter() - t1) * 1000)
        if answer2:
            verdict = await grounding.verify_docs_answer(question, answer2, chunks, sources2,
                                                         timeout_s=_budget(settings.safety_timeout_s),
                                                         label="S13 Critic (regenerate)")
            answer, sources = answer2, sources2
        if not verdict.grounded and verdict.available:
            passages, psources = grounding.passages_fallback(chunks, question=question) if score >= threshold else ("", [])
            tr.step("Passages fallback", "shown" if passages else "none", f"score {score:.3f}")
            answer, sources = passages, psources
            if not passages:
                verdict = verdict.model_copy(update={"grounded": False})
    if not verdict.available:
        out["s13_rejected"] = True
        emit(Event(type="replace", section=section, text=""))
        out["verdict"] = verdict.model_dump()
        return out
    if not answer:
        emit(Event(type="replace", section=section, text=""))
        out["verdict"] = verdict.model_dump()
        return out
    emit(Event(type="replace", section=section, text=answer))
    emit(Event(type="sources", section=section, data={"sources": sources}))
    out.update(answer=answer, sources=sources, verdict=verdict.model_dump())
    return out
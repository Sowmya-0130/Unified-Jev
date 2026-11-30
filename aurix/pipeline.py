"""AURIX v2 orchestration — status enum, cache after safety, LLM budgets."""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Iterator

from aurix.answer import build_answer
from aurix.clarify import needs_clarify
from aurix.config import load_settings
from aurix.db import execute_readonly
from aurix.docs_agent import answer_docs
from aurix.knowledge import load_knowledge
from aurix.router import route_question
from aurix.safety import check_safety
from aurix.sql_agent import generate_sql
from aurix.sql_validate import validate_sql
from aurix.status import Status
from aurix.trace import begin_trace, get_trace

_CACHE: dict[str, dict[str, Any]] = {}


def _cache_key(question: str, dataset_pick: str | None, data_version: str) -> str:
    raw = f"{data_version}|{dataset_pick or ''}|{question.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _response(
    status: Status,
    answer: str = "",
    *,
    options: list | None = None,
    clarify_question: str | None = None,
    sql: str | None = None,
    dataset: str | None = None,
    extras: dict | None = None,
) -> dict[str, Any]:
    tr = get_trace()
    out: dict[str, Any] = {
        "status": status.value,
        "answer": answer,
        "query_answer": answer,
        "final_answer": {"query_answer": answer, "llm_answer": ""},
        "options": options or [],
        "clarifying_question": clarify_question,
        "sql": sql,
        "dataset": dataset,
        "llm_calls": tr.llm_calls,
        "db_calls": tr.db_calls,
        "latency_ms": tr.latency_ms,
        "request_id": tr.request_id,
        "pipeline": "v2",
    }
    if extras:
        out.update(extras)
    return out


def _infer_dataset(kb, question: str, session_dataset: str | None) -> str | None:
    if session_dataset:
        return session_dataset
    named = kb.named_dataset_in_question(question)
    if named:
        return named
    # single-candidate glossary term → that dataset
    terms = kb.ambiguous_terms(question)
    if terms:
        cands = kb.glossary_candidates(terms[0])
        ds = {c.get("dataset") for c in cands if c.get("dataset") and not kb.is_internal(str(c["dataset"]))}
        if len(ds) == 1:
            return next(iter(ds))
    return None


def _run_sql(kb, question: str, dataset_id: str) -> dict[str, Any]:
    settings = kb.settings
    gen = generate_sql(kb, question, dataset_id, settings=settings)
    if gen.get("needs_clarification"):
        opts = gen.get("options") or []
        return _response(
            Status.CLARIFY,
            clarify_question=str(gen.get("clarifying_question") or "Which dataset should I use?"),
            options=opts,
            dataset=dataset_id,
        )
    sql = str(gen.get("sql") or "")
    plan = gen.get("plan") if isinstance(gen.get("plan"), dict) else {}
    if gen.get("_invalid"):
        # one repair
        gen2 = generate_sql(
            kb,
            question,
            dataset_id,
            settings=settings,
            repair_error=str((gen.get("_validate") or {}).get("message") or "invalid sql"),
            prior_sql=sql,
        )
        sql = str(gen2.get("sql") or sql)
        plan = gen2.get("plan") if isinstance(gen2.get("plan"), dict) else plan
        vr = validate_sql(sql, kb, dataset_id)
        if not vr.ok:
            return _response(Status.ERROR, f"SQL validation failed: {vr.message}", dataset=dataset_id, sql=sql)

    try:
        rows = execute_readonly(sql, timeout_s=settings.sql_timeout_s)
    except Exception as exc:  # noqa: BLE001
        # one execution repair
        gen2 = generate_sql(
            kb,
            question,
            dataset_id,
            settings=settings,
            repair_error=f"{type(exc).__name__}: {exc}",
            prior_sql=sql,
        )
        sql2 = str(gen2.get("sql") or "")
        plan = gen2.get("plan") if isinstance(gen2.get("plan"), dict) else plan
        vr = validate_sql(sql2, kb, dataset_id)
        if not vr.ok or not sql2:
            return _response(Status.ERROR, f"SQL execution failed: {exc}", dataset=dataset_id, sql=sql)
        try:
            rows = execute_readonly(sql2, timeout_s=settings.sql_timeout_s)
            sql = sql2
        except Exception as exc2:  # noqa: BLE001
            return _response(Status.ERROR, f"SQL execution failed: {exc2}", dataset=dataset_id, sql=sql2)

    # LLM budget for SQL path: generator + optional repair + optional insight
    # Insight only if rows > 3 and we still have budget room (max 2 + 1 repair already used)
    status, answer = build_answer(
        rows,
        plan,
        question,
        allow_insight=len(rows) > 3 and get_trace().llm_calls < settings.max_llm_sql + 1,
        llm_timeout_s=settings.llm_timeout_s,
    )
    return _response(status, answer, sql=sql, dataset=dataset_id, extras={"row_count": len(rows)})


def run_pipeline(
    question: str,
    *,
    session: dict[str, Any] | None = None,
    progress_callback=None,
) -> dict[str, Any]:
    """Main v2 entry. `session` may contain dataset_pick."""
    begin_trace()
    settings = load_settings()
    session = session if isinstance(session, dict) else {}
    dataset_pick = session.get("dataset_pick")

    # S1
    blocked, reason = check_safety(question, timeout_s=settings.safety_timeout_s)
    if blocked is not None:
        return _response(blocked, reason)

    # cache
    ck = _cache_key(question, dataset_pick, settings.data_version)
    if ck in _CACHE and not session.get("bypass_cache"):
        hit = dict(_CACHE[ck])
        hit["cache_hit"] = True
        hit["latency_ms"] = get_trace().latency_ms
        return hit

    kb = load_knowledge()
    # OUT_OF_SCOPE: internal-only ask
    if dataset_pick and kb.is_internal(str(dataset_pick)):
        return _response(Status.OUT_OF_SCOPE, "That dataset is internal and excluded from answers.")

    # Clarify before route when SQL-likely ambiguous measure
    clarify = needs_clarify(kb, question, session_dataset=dataset_pick)
    route = route_question(
        question,
        schema_summary="SQL tables and document indexes are available.",
        timeout_s=settings.route_timeout_s,
        low_confidence=settings.route_low_confidence,
    )

    if clarify and route in {"SQL", "BOTH"} and not dataset_pick:
        term, opts = clarify
        resp = _response(
            Status.CLARIFY,
            clarify_question=f"Which {term} did you mean?",
            options=opts,
        )
        return resp

    dataset_id = _infer_dataset(kb, question, dataset_pick)

    if route == "DOCS":
        status, answer, sources = answer_docs(kb, question)
        resp = _response(status, answer, extras={"sources": sources})
        _CACHE[ck] = dict(resp)
        return resp

    if route == "BOTH":
        sql_part = None
        if dataset_id:
            sql_part = _run_sql(kb, question, dataset_id)
        status_d, docs_answer, sources = answer_docs(kb, question)
        parts = []
        if sql_part and sql_part.get("answer"):
            parts.append(str(sql_part["answer"]))
        if docs_answer:
            parts.append(docs_answer)
        status = Status.OK
        if sql_part and sql_part.get("status") == Status.NO_ROWS.value and not docs_answer:
            status = Status.NO_ROWS
        if sql_part and sql_part.get("status") == Status.CLARIFY.value:
            return sql_part
        resp = _response(
            status,
            "\n\n".join(parts),
            sql=sql_part.get("sql") if sql_part else None,
            dataset=dataset_id,
            extras={"sources": sources, "sql_status": (sql_part or {}).get("status")},
        )
        if status == Status.OK:
            _CACHE[ck] = dict(resp)
        return resp

    # SQL
    if not dataset_id:
        # force clarify from first ambiguous term or generic
        clarify2 = needs_clarify(kb, question, session_dataset=None)
        if clarify2:
            term, opts = clarify2
            return _response(
                Status.CLARIFY,
                clarify_question=f"Which {term} did you mean?",
                options=opts,
            )
        return _response(Status.CLARIFY, clarify_question="Which dataset should I use?", options=[])

    if kb.is_internal(dataset_id):
        return _response(Status.OUT_OF_SCOPE, "That dataset is internal and excluded from answers.")

    resp = _run_sql(kb, question, dataset_id)
    if resp.get("status") == Status.OK.value:
        _CACHE[ck] = dict(resp)
    return resp


def stream_pipeline(question: str, *, session: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
    """Yield progress then final — real streaming hook for UI."""
    yield {"event": "start", "ts": time.time()}
    out = run_pipeline(question, session=session)
    yield {"event": "final", "response": out}

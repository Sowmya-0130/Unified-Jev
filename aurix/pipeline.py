"""AURIX v2 orchestration — S1∥S4 → DOCS or dataset decision → SQL/BOTH."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import Any, Iterator

from aurix.answer import build_answer, user_safe_error
from aurix.config import load_settings
from aurix.dataset_decide import decide_dataset, strip_dataset_name_tokens
from aurix.db import execute_readonly, warm_db_pool
from aurix.docs_agent import answer_docs, build_docs_index, retrieve_docs
from aurix.executor import get_executor
from aurix.knowledge import load_knowledge
from aurix.llm import warm_llm_client
from aurix.router import route_question
from aurix.safety import check_safety
from aurix.sql_agent import generate_sql
from aurix.sql_validate import id_tokens_raw, validate_sql
from aurix.status import Status
from aurix.trace import begin_trace, get_trace, submit_with_trace

log = logging.getLogger("aurix.pipeline")

_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_CACHE_MAX = 512
_WARMED = False
JEV_OK = True
_WARM_LOCK = threading.Lock()


def clear_pipeline_cache() -> None:
    _CACHE.clear()


def warm_runtime() -> None:
    with _WARM_LOCK:
        _warm_runtime_locked()


def runtime_is_warm() -> bool:
    return _WARMED


def _cache_put(key: str, resp: dict[str, Any]) -> None:
    if str(resp.get("status")) != Status.OK.value:
        return
    _CACHE[key] = dict(resp)
    _CACHE.move_to_end(key)
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)


def _id_conversion_no_rows(question: str, sql: str) -> dict[str, Any] | None:
    ids = id_tokens_raw(question)
    if ids:
        return _response(
            Status.NO_ROWS,
            f"No matching record for {', '.join(ids)}.",
            sql=sql,
        )
    return None


def _warm_runtime_locked() -> None:
    """Precompute ALL dataset embeddings; real JEV S1+S4; JEV unavailable is non-fatal."""
    global _WARMED, JEV_OK
    if _WARMED:
        return
    errors: list[str] = []
    try:
        warm_db_pool()
    except Exception as exc:  # noqa: BLE001
        errors.append(f"db_pool:{type(exc).__name__}:{exc}")
    try:
        warm_llm_client()
    except Exception as exc:  # noqa: BLE001
        errors.append(f"llm:{type(exc).__name__}:{exc}")
    try:
        kb = load_knowledge()
        stats = kb.precompute_all_embeddings()
        if int(stats.get("datasets") or 0) == 0:
            errors.append("embeddings:0")
        kb.warm_routing_indexes()
        n_docs = build_docs_index(kb, force=True)
        log.info("warm docs_index chunks=%s embed_stats=%s", n_docs, stats)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"knowledge:{type(exc).__name__}:{exc}")
    try:
        begin_trace()
        settings = load_settings()
        try:
            blocked, reason = check_safety("ping", timeout_s=settings.safety_timeout_s)
            log.info("warm S1 blocked=%s reason=%s", blocked, reason)
            if blocked is Status.REFUSED or "unavailable" in str(reason).lower():
                JEV_OK = False
                log.error("warm S1 JEV unavailable")
        except TimeoutError:
            log.warning("warm S1 timeout (retry once)")
            try:
                blocked, reason = check_safety("ping", timeout_s=settings.safety_timeout_s)
                log.info("warm S1 retry blocked=%s reason=%s", blocked, reason)
                if blocked is Status.REFUSED or "unavailable" in str(reason).lower():
                    JEV_OK = False
                    log.error("warm S1 JEV unavailable")
            except Exception as exc2:  # noqa: BLE001
                log.warning("warm S1 unavailable: %s", type(exc2).__name__)
                JEV_OK = False
                log.error("warm S1 JEV unavailable")
    except Exception as exc:  # noqa: BLE001
        log.warning("warm S1 error: %s: %s", type(exc).__name__, exc)
    try:
        settings = load_settings()
        route = route_question(
            "ping",
            schema_summary="SQL tables and document indexes are available.",
            timeout_s=settings.route_timeout_s,
            low_confidence=settings.route_low_confidence,
        )
        log.info("warm S4 route=%s", route)
    except Exception as exc:  # noqa: BLE001
        log.warning("warm S4 error: %s: %s", type(exc).__name__, exc)
    if errors:
        msg = "warm_runtime failed: " + "; ".join(errors)
        log.error(msg)
        raise RuntimeError(msg)
    _WARMED = True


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
        "stages_ms": dict(tr.stages_ms),
        "request_id": tr.request_id,
        "pipeline": "v2",
    }
    if extras:
        out.update(extras)
    return out


def _run_sql(kb, question: str, dataset_id: str, *, stripped_q: str | None = None) -> dict[str, Any]:
    settings = kb.settings
    fq = stripped_q or question
    tr = get_trace()

    def _gen_step(label: str, g: dict[str, Any], t0: float) -> None:
        ms = (time.perf_counter() - t0) * 1000
        from aurix.llm import llm_timeline_detail

        agent = "Sql_Generator_repair" if "repair" in label else "Sql_Generator"
        usage = llm_timeline_detail(agent)
        if g.get("cannot_answer_from_tables"):
            detail = "tables cannot answer -> documents"
            if usage:
                detail += f" | {usage}"
            tr.step(label, "NO TABLE ANSWER", detail, ms)
            return
        v = g.get("_validate") or {}
        verdict = "SQL ok" if v.get("ok", True) and g.get("sql") else "SQL invalid"
        why = "" if verdict == "SQL ok" else f"{v.get('message') or 'empty sql'} | "
        detail = f"[{dataset_id}] {why}"
        if usage:
            detail += f"{usage} | "
        tr.step(label, verdict, detail + str(g.get("sql") or ""), ms)

    t0 = time.perf_counter()
    gen = generate_sql(
        kb, question, dataset_id, settings=settings, filter_question=fq
    )
    _gen_step("Sql_Generator (LLM)", gen, t0)
    docs_sub = str(gen.get("docs_subquestion") or "").strip()
    if gen.get("cannot_answer_from_tables"):
        return _response(
            Status.OK,
            "",
            dataset=dataset_id,
            extras={"cannot_answer_from_tables": True, "docs_subquestion": docs_sub},
        )
    if gen.get("needs_clarification"):
        gen = generate_sql(
            kb,
            question,
            dataset_id,
            settings=settings,
            force=True,
            repair_error="dataset bound; write SQL",
            filter_question=fq,
        )
        docs_sub = str(gen.get("docs_subquestion") or docs_sub).strip()
        if gen.get("cannot_answer_from_tables"):
            return _response(
                Status.OK,
                "",
                dataset=dataset_id,
                extras={"cannot_answer_from_tables": True, "docs_subquestion": docs_sub},
            )

    sql = str(gen.get("sql") or "")
    plan = gen.get("plan") if isinstance(gen.get("plan"), dict) else {}
    value_hits = gen.get("_value_hits") or kb.value_resolve(fq, dataset_id)
    if gen.get("_invalid") or not sql:
        repair_msg = str((gen.get("_validate") or {}).get("message") or "invalid sql")
        log.warning("sql invalid dataset=%s: %s", dataset_id, repair_msg)
        cols = gen.get("_column_lists") or {}
        if cols:
            repair_msg += " | real columns: " + json.dumps(cols, ensure_ascii=False)[:4000]
        t0 = time.perf_counter()
        gen2 = generate_sql(
            kb,
            question,
            dataset_id,
            settings=settings,
            repair_error=repair_msg,
            prior_sql=sql,
            force=True,
            filter_question=fq,
        )
        _gen_step("Sql_Generator repair", gen2, t0)
        docs_sub = str(gen2.get("docs_subquestion") or docs_sub).strip()
        if gen2.get("cannot_answer_from_tables"):
            return _response(
                Status.OK,
                "",
                dataset=dataset_id,
                extras={"cannot_answer_from_tables": True, "docs_subquestion": docs_sub},
            )
        sql = str(gen2.get("sql") or sql)
        plan = gen2.get("plan") if isinstance(gen2.get("plan"), dict) else plan
        value_hits = gen2.get("_value_hits") or value_hits
        vr = validate_sql(sql, kb, dataset_id, question=fq, value_hits=value_hits)
        if not vr.ok or not sql:
            log.warning("sql validation failed after repair: %s", vr.message)
            return _response(
                Status.ERROR, user_safe_error("error"), dataset=dataset_id, sql=sql,
                extras={"docs_subquestion": docs_sub},
            )

    t0 = time.perf_counter()
    try:
        rows = execute_readonly(sql, timeout_s=settings.sql_timeout_s)
        timing = next(
            (event for event in reversed(tr.events) if event.get("name") == "db_timing"),
            {},
        )
        detail = (
            f"connect {float(timing.get('connect_ms') or 0) / 1000:.2f}s "
            f"query {float(timing.get('query_ms') or 0) / 1000:.2f}s"
        )
        tr.step("Sql_tool (DB read-only)", f"{len(rows)} row(s)", detail, (time.perf_counter() - t0) * 1000)
    except Exception as exc:  # noqa: BLE001
        tr.step("Sql_tool (DB read-only)", "SQL ERROR", str(exc)[:160], (time.perf_counter() - t0) * 1000)
        msg = str(exc).lower()
        if any(s in msg for s in ("8114", "(245)", "22018", "conversion failed", "error converting")):
            no_rows = _id_conversion_no_rows(question, sql)
            if no_rows:
                no_rows["dataset"] = dataset_id
                return no_rows
        log.warning("sql exec failed: %s: %s", type(exc).__name__, exc)
        t0 = time.perf_counter()
        gen2 = generate_sql(
            kb,
            question,
            dataset_id,
            settings=settings,
            repair_error=f"{type(exc).__name__}: {exc}",
            prior_sql=sql,
            force=True,
            filter_question=fq,
        )
        docs_sub = str(gen2.get("docs_subquestion") or docs_sub).strip()
        _gen_step("Sql_Generator repair", gen2, t0)
        sql2 = str(gen2.get("sql") or "")
        plan = gen2.get("plan") if isinstance(gen2.get("plan"), dict) else plan
        value_hits = gen2.get("_value_hits") or value_hits
        vr = validate_sql(sql2, kb, dataset_id, question=fq, value_hits=value_hits)
        if not vr.ok or not sql2:
            return _response(
                Status.ERROR, user_safe_error("error"), dataset=dataset_id, sql=sql,
                extras={"docs_subquestion": docs_sub},
            )
        t0 = time.perf_counter()
        try:
            rows = execute_readonly(sql2, timeout_s=settings.sql_timeout_s)
            timing = next(
                (event for event in reversed(tr.events) if event.get("name") == "db_timing"),
                {},
            )
            detail = (
                f"connect {float(timing.get('connect_ms') or 0) / 1000:.2f}s "
                f"query {float(timing.get('query_ms') or 0) / 1000:.2f}s"
            )
            tr.step("Sql_tool retry", f"{len(rows)} row(s)", detail, (time.perf_counter() - t0) * 1000)
            sql = sql2
        except Exception as exc2:  # noqa: BLE001
            msg2 = str(exc2).lower()
            if any(s in msg2 for s in ("8114", "(245)", "22018", "conversion failed", "error converting")):
                no_rows = _id_conversion_no_rows(question, sql2)
                if no_rows:
                    no_rows["dataset"] = dataset_id
                    no_rows["extras"] = {"docs_subquestion": docs_sub}
                    return no_rows
            log.warning("sql exec retry failed: %s: %s", type(exc2).__name__, exc2)
            return _response(
                Status.ERROR, user_safe_error("error"), dataset=dataset_id, sql=sql2,
                extras={"docs_subquestion": docs_sub},
            )

    unit = kb.currency_for(dataset_id)
    status, answer = build_answer(
        rows,
        plan,
        question,
        sql=sql,
        allow_insight=False,
        llm_timeout_s=settings.llm_timeout_s,
        known_unit=unit,
        ranked_top_n=settings.ranked_top_n,
        list_cap=settings.list_cap,
    )
    tr.step("Answer builder (code)", status.value, "template from rows + grounding check")
    return _response(
        status,
        answer,
        sql=sql,
        dataset=dataset_id,
        extras={"row_count": len(rows), "docs_subquestion": docs_sub},
    )


def _s1_with_retry(question: str, timeout_s: float) -> tuple[Status | None, str]:
    """S1 timeout → retry once → REFUSED (fail-closed)."""
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            return check_safety(question, timeout_s=timeout_s)
        except TimeoutError as exc:
            last_exc = exc
            log.warning("S1 timeout attempt=%s", attempt)
            continue
        except Exception as exc:  # noqa: BLE001
            log.warning("S1 error: %s", type(exc).__name__)
            return Status.REFUSED, user_safe_error("refused")
    log.error("S1 failed after retry: %s", last_exc)
    return Status.REFUSED, user_safe_error("refused")


def _s4_safe(question: str, timeout_s: float, low_confidence: float) -> str:
    try:
        return route_question(
            question,
            schema_summary="SQL tables and document indexes are available.",
            timeout_s=timeout_s,
            low_confidence=low_confidence,
        )
    except TimeoutError:
        log.warning("S4 timeout → BOTH")
        return "BOTH"
    except Exception as exc:  # noqa: BLE001
        log.warning("S4 error %s → BOTH", type(exc).__name__)
        return "BOTH"


def run_pipeline(
    question: str,
    *,
    session: dict[str, Any] | None = None,
    progress_callback=None,
) -> dict[str, Any]:
    try:
        resp = _run_pipeline_inner(
            question,
            session=session,
            progress_callback=progress_callback,
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("pipeline inner failure")
        get_trace().step("Pipeline", "ERROR", f"{type(exc).__name__}")
        resp = _response(Status.ERROR, user_safe_error("error"))
    return _finish_timeline(question, resp)


def _finish_timeline(question: str, resp: dict[str, Any]) -> dict[str, Any]:
    """Attach the request timeline to the response and print it to the terminal.

    Shows, for every question: who decided what (JEV S1/S4/S13, dataset decision,
    Sql_Generator, Sql_tool, llm_answer_maker), the decision and the time taken.
    Set AURIX_TRACE_PRINT=0 to silence the terminal print (the UI panel still gets it).
    """
    tr = get_trace()
    status = str(resp.get("status") or "")
    answer = str(resp.get("answer") or resp.get("clarifying_question") or "")
    is_table = bool(re.search(r"(?m)^\s*\|.+\|\s*$", answer))
    detail = (
        f"table: {int(resp.get('row_count') or 0)} rows"
        if is_table
        else f"{answer[:140]} | total {tr.latency_ms / 1000:.2f}s llm={tr.llm_calls} db={tr.db_calls}"
    )
    tr.step(
        "Answer",
        status,
        detail,
    )
    resp["steps"] = list(tr.steps)
    if os.environ.get("AURIX_TRACE_PRINT", "1").strip().lower() not in {"0", "false", "no", "off"}:
        q = " ".join(str(question).split())[:160]
        lines = [f"[AURIX {tr.request_id[:6]}] Question: {q}", *tr.timeline_lines()]
        print("\n".join(lines), flush=True)
    return resp


def _run_pipeline_inner(
    question: str,
    *,
    session: dict[str, Any] | None = None,
    progress_callback=None,
) -> dict[str, Any]:
    try:
        warm_runtime()
    except Exception as exc:  # noqa: BLE001
        log.exception("warm_runtime failed")
        begin_trace()
        return _response(Status.ERROR, user_safe_error("error"), extras={"warm_error": str(exc)})

    begin_trace()
    settings = load_settings()
    session = session if isinstance(session, dict) else {}
    dataset_pick = session.get("dataset_pick")

    def _s1():
        tr = get_trace()
        tr.stage_begin("S1")
        try:
            return _s1_with_retry(question, settings.safety_timeout_s)
        finally:
            tr.stage_end("S1")

    def _s4():
        tr = get_trace()
        tr.stage_begin("S4")
        try:
            return _s4_safe(question, settings.route_timeout_s, settings.route_low_confidence)
        finally:
            tr.stage_end("S4")

    # Module-level executor — never `with ThreadPoolExecutor` around timed waits
    pool = get_executor()
    fut_s1 = submit_with_trace(pool, _s1)
    fut_s4 = None if dataset_pick else submit_with_trace(pool, _s4)

    _route_seen: list[str] = []

    def _route_result() -> str:
        if fut_s4 is None:
            route_val, why = "SQL", "user picked a dataset"
        else:
            try:
                route_val, why = fut_s4.result(timeout=max(2.0, settings.route_timeout_s * 2 + 4)), ""
            except (TimeoutError, FuturesTimeout):
                fut_s4.cancel()
                route_val, why = "BOTH", "timeout -> BOTH"
        if not _route_seen:
            _route_seen.append(route_val)
            tr_ = get_trace()
            retry_event = next(
                (
                    event
                    for event in reversed(tr_.events)
                    if event.get("name") == "jev_route_retry"
                ),
                None,
            )
            circuit_open = any(
                event.get("name") == "jev_route_circuit_open"
                for event in tr_.events
            )
            if circuit_open:
                why = "JEV busy (circuit open)"
            elif retry_event:
                why = f"retry {retry_event.get('retries')} ({retry_event.get('reason')})"
            tr_.step("S4 Route (JEV)", route_val, why, tr_.stages_ms.get("S4"))
        return route_val

    try:
        blocked, reason = fut_s1.result(timeout=max(2.0, settings.safety_timeout_s * 2 + 4))
    except (TimeoutError, FuturesTimeout):
        fut_s1.cancel()
        blocked, reason = Status.REFUSED, user_safe_error("refused")
    tr = get_trace()
    tr.step("S1 Safety (JEV)", "BLOCKED" if blocked is not None else "ALLOWED",
            "" if blocked is None else str(reason or ""), tr.stages_ms.get("S1"))

    if blocked is not None:
        message = (
            "The safety service is busy. Please try again in a minute."
            if reason == "JEV busy (circuit open)"
            else user_safe_error("refused")
        )
        return _response(blocked, message)

    ck = _cache_key(question, dataset_pick, settings.data_version)
    if ck in _CACHE and not session.get("bypass_cache"):
        if fut_s4 is not None:
            _route_result()
        hit = dict(_CACHE[ck])
        get_trace().step("Cache", "HIT", "same question answered before")
        hit["cache_hit"] = True
        hit["latency_ms"] = get_trace().latency_ms
        return hit

    kb = load_knowledge()

    if dataset_pick:
        get_trace().step("Dataset decision", "USE", f"{dataset_pick} (picked by user)")
        if kb.is_internal(dataset_pick):
            return _response(Status.OUT_OF_SCOPE, user_safe_error("oos"))
        stripped = strip_dataset_name_tokens(kb, question)
        resp = _run_sql(kb, question, dataset_pick, stripped_q=stripped)
        if resp.get("cannot_answer_from_tables"):
            resp = _response(
                Status.OUT_OF_SCOPE, user_safe_error("oos"), dataset=dataset_pick
            )
        if resp.get("status") == Status.OK.value:
            _cache_put(ck, resp)
        return resp

    predecision = decide_dataset(
        kb, question, docs_score=0.0, semantic_clarify=False
    )
    if predecision.kind == "OUT_OF_SCOPE":
        get_trace().step("Dataset decision", "OUT_OF_SCOPE", "question names an internal/excluded table")
        return _response(Status.OUT_OF_SCOPE, user_safe_error("oos"))

    if predecision.kind == "CLARIFY":
        route = _route_result()
        if route == "SQL":
            decision = predecision
            docs_score, docs_chunks = 0.0, []
            docs_future = None
        else:
            docs_future = submit_with_trace(
                pool, retrieve_docs, kb, question, top=kb.settings.docs_top_k
            )
    else:
        docs_future = submit_with_trace(
            pool, retrieve_docs, kb, question, top=kb.settings.docs_top_k
        )
        route = _route_result()

    if docs_future is not None:
        docs_score, docs_chunks = docs_future.result()
        top_src = docs_chunks[0].get("source") if docs_chunks else "-"
        get_trace().step("Docs retriever", f"score {docs_score:.3f}", f"top source: {top_src}")

    from aurix.dataset_decide import _named_dataset

    named_ds = _named_dataset(kb, question)
    if route == "DOCS" and named_ds and not kb.is_internal(named_ds):
        route = "BOTH"  # named dataset: try SQL; docs leg/fallback covers policy questions
        get_trace().step("Route override", "BOTH", f"question names dataset {named_ds}")
    if route == "DOCS":
        status, answer, sources = answer_docs(
            kb, question, chunks=docs_chunks, score=docs_score
        )
        if not answer:
            resp = _response(
                Status.OUT_OF_SCOPE, user_safe_error("oos"),
                extras={"sources": sources, "docs_score": docs_score},
            )
        else:
            resp = _response(status, answer, extras={"sources": sources, "docs_score": docs_score})
        _cache_put(ck, resp)
        return resp

    if predecision.kind != "CLARIFY" or docs_future is not None:
        decision = decide_dataset(kb, question, docs_score=docs_score)
    stripped = decision.stripped_question or strip_dataset_name_tokens(kb, question)
    _detail = decision.dataset or (f"term '{decision.term}'" if decision.term else "")
    if decision.kind == "CLARIFY":
        _detail = f"term '{decision.term}' in {len(decision.options or [])} datasets -> ask user"
    get_trace().step("Dataset decision", decision.kind, _detail)

    if decision.kind == "OUT_OF_SCOPE":
        return _response(Status.OUT_OF_SCOPE, user_safe_error("oos"))

    if decision.kind == "CLARIFY":
        opts = decision.options or []
        if not opts:
            return _response(Status.CLARIFY, clarify_question="Which dataset should I use?", options=[])
        return _response(
            Status.CLARIFY,
            clarify_question=f"Which {decision.term or 'dataset'} did you mean?",
            options=opts,
        )

    if decision.kind == "DOCS":
        status, answer, sources = answer_docs(
            kb, question, chunks=docs_chunks, score=docs_score
        )
        if answer:
            resp = _response(status, answer, extras={"sources": sources, "docs_score": docs_score})
            _cache_put(ck, resp)
            return resp
        return _response(
            Status.OUT_OF_SCOPE, user_safe_error("oos"), extras={"docs_score": docs_score}
        )

    if decision.kind == "DOCS_OR_OOS":
        thr = float(kb.settings.docs_score_threshold or kb.settings.glossary_cosine_threshold)
        status, answer, sources = answer_docs(
            kb, question, chunks=docs_chunks, score=docs_score
        )
        if answer and docs_score >= thr:
            resp = _response(status, answer, extras={"sources": sources, "docs_score": docs_score})
            _cache_put(ck, resp)
            return resp
        return _response(
            Status.OUT_OF_SCOPE, user_safe_error("oos"), extras={"docs_score": docs_score}
        )

    dataset_id = decision.dataset
    if not dataset_id:
        return _response(Status.OUT_OF_SCOPE, user_safe_error("oos"))
    if kb.is_internal(dataset_id):
        return _response(Status.OUT_OF_SCOPE, user_safe_error("oos"))

    if route == "BOTH":
        pool = get_executor()
        sql_fut = submit_with_trace(
            pool, _run_sql, kb, question, dataset_id, stripped_q=stripped
        )
        docs_fut = submit_with_trace(
            pool, answer_docs, kb, question, chunks=docs_chunks, score=docs_score
        )
        sql_part = sql_fut.result(timeout=max(5.0, kb.settings.sql_timeout_s + 5))
        _s, docs_answer, sources = docs_fut.result(timeout=max(5.0, kb.settings.llm_timeout_s + 5))
        docs_sub = str(sql_part.get("docs_subquestion") or "").strip()
        if not docs_answer or str(docs_answer).lower().startswith("not found"):
            docs_answer = ""
            sources = []
        if docs_sub:
            sub_score, sub_chunks = retrieve_docs(
                kb, docs_sub, top=kb.settings.docs_top_k
            )
            _sub_status, sub_answer, sub_sources = answer_docs(
                kb,
                docs_sub,
                docs_query=docs_sub,
                chunks=sub_chunks,
                score=sub_score,
            )
            if sub_answer and not sub_answer.lower().startswith("not found"):
                docs_answer, sources = sub_answer, sub_sources

        if sql_part.get("status") == Status.NO_ROWS.value:
            parts = [str(sql_part.get("answer") or "")]
            if docs_answer:
                parts.append(docs_answer)
            return _response(
                Status.NO_ROWS,
                "\n\n".join(p for p in parts if p),
                sql=sql_part.get("sql"),
                dataset=dataset_id,
                extras={"sources": sources, "sql_status": Status.NO_ROWS.value},
            )
        if sql_part.get("cannot_answer_from_tables"):
            if docs_answer:
                return _response(Status.OK, docs_answer, dataset=dataset_id, extras={"sources": sources})
            # fall back to full-question docs chunks already retrieved
            _s, full_docs, sources2 = answer_docs(
                kb, question, chunks=docs_chunks, score=docs_score
            )
            if full_docs:
                return _response(Status.OK, full_docs, dataset=dataset_id, extras={"sources": sources2})
            return _response(Status.OUT_OF_SCOPE, user_safe_error("oos"), dataset=dataset_id)

        parts = []
        if sql_part.get("answer"):
            parts.append(str(sql_part["answer"]))
        if docs_answer:
            parts.append(docs_answer)
        resp = _response(
            Status.OK if sql_part.get("status") == Status.OK.value else Status(sql_part.get("status") or "OK"),
            "\n\n".join(parts),
            sql=sql_part.get("sql"),
            dataset=dataset_id,
            extras={"sources": sources, "sql_status": sql_part.get("status")},
        )
        _cache_put(ck, resp)
        return resp

    resp = _run_sql(kb, question, dataset_id, stripped_q=stripped)
    if resp.get("cannot_answer_from_tables"):
        status, answer, sources = answer_docs(
            kb, question, chunks=docs_chunks, score=docs_score
        )
        if answer and not str(answer).lower().startswith("not found"):
            resp = _response(status, answer, dataset=dataset_id, extras={"sources": sources})
        else:
            resp = _response(Status.OUT_OF_SCOPE, user_safe_error("oos"), dataset=dataset_id)
        _cache_put(ck, resp)
        return resp
    docs_sub = str(resp.get("docs_subquestion") or "").strip()
    if docs_sub and resp.get("status") == Status.OK.value:
        sub_score, sub_chunks = retrieve_docs(
            kb, docs_sub, top=kb.settings.docs_top_k
        )
        _doc_status, docs_answer, sources = answer_docs(
            kb,
            docs_sub,
            docs_query=docs_sub,
            chunks=sub_chunks,
            score=sub_score,
        )
        if docs_answer and not docs_answer.lower().startswith("not found"):
            sql_answer = str(resp.get("answer") or "")
            resp = _response(
                Status.OK,
                "\n\n".join(part for part in (sql_answer, docs_answer) if part),
                sql=resp.get("sql"),
                dataset=dataset_id,
                extras={
                    "sources": sources,
                    "sql_status": resp.get("status"),
                    "docs_subquestion": docs_sub,
                },
            )
            _cache_put(ck, resp)
            return resp
    if resp.get("status") == Status.OK.value:
        _cache_put(ck, resp)
    return resp


def stream_pipeline(question: str, *, session: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
    yield {"event": "start", "ts": time.time()}
    out = run_pipeline(question, session=session)
    yield {"event": "final", "response": out}

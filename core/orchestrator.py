"""AURIX orchestrator — the diagram, end to end, as an async event stream.

    question
      ├─ in parallel (~1 s): S1 safety · S4 route · schema linking · S3 cache · question embedding
      │                      (+ document retrieval, read-only, so it is ready when needed)
      ├─ gatekeeper: blocked -> stop · cached -> answer now · out of scope -> stop
      ├─ dispatch:   unclear -> clarification buttons · documents · database · both (in parallel)
      └─ answer shown -> background telemetry (evaluation_agent, critic_agent)

Nothing executes against the database and no answer is written before S1 says ALLOWED.
`ask()` yields Events (steps, tokens, tables, final). `run_pipeline()` in core.api returns the final dict.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any, AsyncIterator

from agents import cache as answer_cache
from agents import telemetry
from agents.answer_format import user_safe_error
from agents.router import route_question
from agents.safety import check_safety
from agents.schema_linker import link_schema
from core import flows
from core.config import load_settings
from core.gatekeeper import dispatch, preflight
from core.models import Event, GateAction, LinkResult, RouteResult, final_event
from core.status import Status
from core.trace import RequestDeadlineExceeded, begin_trace, get_trace, remaining_request_s
from core.warmup import ensure_warm
from integrations.knowledge import load_knowledge

log = logging.getLogger("aurix.orchestrator")

TOO_LONG = "This request took too long. Please try again."


class _Run:
    """State of one request: emitted events, answer sections and timing."""

    def __init__(self, question: str, session: dict[str, Any], queue: asyncio.Queue) -> None:
        self.question = question
        self.session = session
        self.queue = queue
        self.loop = asyncio.get_running_loop()
        self.first_answer_ms: float | None = None
        self.route: str | None = None
        self.tasks: list[asyncio.Task] = []

    def emit(self, event: Event) -> None:
        """Thread-safe: steps can come from worker threads."""
        if event.type in {"table", "token"} and self.first_answer_ms is None:
            self.first_answer_ms = get_trace().latency_ms
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            self.queue.put_nowait(event)
        else:
            self.loop.call_soon_threadsafe(self.queue.put_nowait, event)

    def task(self, coro) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self.tasks.append(t)
        return t

    def cancel_pending(self) -> None:
        for t in self.tasks:
            if not t.done():
                t.cancel()


def response(status: Status, answer: str = "", *, run: _Run | None = None, options: list | None = None,
             clarify_question: str | None = None, sql: str | None = None, dataset: str | None = None,
             extras: dict | None = None) -> dict[str, Any]:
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
        "route": run.route if run else None,
        "insight": "",
        "sources": [],
        "llm_calls": tr.llm_calls,
        "db_calls": tr.db_calls,
        "latency_ms": tr.latency_ms,
        "first_answer_ms": run.first_answer_ms if run else None,
        "stages_ms": dict(tr.stages_ms),
        "request_id": tr.request_id,
        "pipeline": "v3",
    }
    if extras:
        out.update(extras)
    return out


def _with_sources(answer: str, sources: list[str]) -> str:
    return answer + ("\n\nSources: " + ", ".join(sources) if answer and sources else "")


async def _bounded(task: asyncio.Task, budget_s: float, fallback: Any) -> Any:
    left = remaining_request_s()
    budget = budget_s if left is None else max(0.01, min(budget_s, left))
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=budget)
    except (TimeoutError, asyncio.TimeoutError):
        task.cancel()
        return fallback
    except Exception:  # noqa: BLE001
        log.exception("pre-flight task failed")
        return fallback


async def _pipeline(run: _Run) -> dict[str, Any]:
    q, session = run.question, run.session
    settings = load_settings()
    if not await ensure_warm():
        return response(Status.ERROR, user_safe_error("error"), run=run, extras={"warm_error": True})
    kb = await asyncio.to_thread(load_knowledge)
    pick = session.get("dataset_pick")
    bypass = bool(session.get("bypass_cache"))
    key = answer_cache.key_for(q, pick, settings.data_version)

    # ---------------------------------------------------------------- parallel pre-flight
    run.emit(Event(type="status", text="Checking the question…"))
    t_s1 = run.task(check_safety(q, timeout_s=settings.safety_timeout_s))
    t_vec = run.task(asyncio.to_thread(kb.embed_cached, q))
    t_s4 = None if pick else run.task(route_question(q, timeout_s=settings.route_timeout_s,
                                                     low_confidence=settings.route_low_confidence))
    t_link = run.task(asyncio.to_thread(link_schema, kb, q, session_dataset=pick, docs_score=None))
    t_cache = None if bypass else run.task(answer_cache.lookup(q, key=key, vector_task=t_vec, dataset_pick=pick,
                                                               settings=settings))
    t_docs = None if pick else run.task(flows.retrieve(kb, q, t_vec))

    from core.models import SafetyResult  # local: keeps the import list short

    safety = await _bounded(t_s1, settings.safety_timeout_s * 2 + 1,
                            SafetyResult(allowed=False, source="fail_closed", reason="safety check timed out"))
    if not safety.allowed:
        gate = preflight(safety, None, None)
        if safety.reason == "safety check timed out":
            get_trace().step("S1 Safety (JEV)", "BLOCKED", safety.reason)
        run.cancel_pending()
        return response(Status.REFUSED, gate.message, run=run)
    cache_res = await _bounded(t_cache, 2.0, None) if t_cache else None
    link: LinkResult | None = await _bounded(t_link, 5.0, None)
    gate = preflight(safety, cache_res, link)
    if gate and gate.action is GateAction.CACHED:
        run.cancel_pending()
        hit = dict(cache_res.response)
        run.route = hit.get("route")
        _replay(run, hit)
        hit.update(cache_hit=True, latency_ms=get_trace().latency_ms, first_answer_ms=run.first_answer_ms,
                   request_id=get_trace().request_id, llm_calls=get_trace().llm_calls, db_calls=get_trace().db_calls)
        return hit
    if gate and gate.action is GateAction.OUT_OF_SCOPE:
        get_trace().step("Dataset decision", "OUT_OF_SCOPE", gate.note)
        run.cancel_pending()
        return response(Status.OUT_OF_SCOPE, user_safe_error("oos"), run=run)
    if link is None:
        run.cancel_pending()
        return response(Status.ERROR, user_safe_error("error"), run=run)

    async def finish(resp: dict[str, Any]) -> dict[str, Any]:
        if str(resp.get("status")) == Status.OK.value and not bypass:
            vec = t_vec.result() if t_vec.done() and not t_vec.cancelled() and not t_vec.exception() else None
            answer_cache.CACHE.max_items = settings.cache_max
            answer_cache.CACHE.put(key, q, vec, pick, resp)
        return resp

    # ---------------------------------------------------------------- user picked a dataset: SQL only
    if pick:
        run.route = "SQL"
        get_trace().step("Dataset decision", "USE", f"{pick} (picked by user)")
        if kb.is_internal(pick):
            return response(Status.OUT_OF_SCOPE, user_safe_error("oos"), run=run)
        part = await flows.run_database(kb, q, pick, stripped=link.stripped_question, emit=run.emit,
                                        dataset_label=_label(kb, pick))
        if part.get("cannot_answer_from_tables"):
            return response(Status.OUT_OF_SCOPE, user_safe_error("oos"), run=run, dataset=pick)
        return await finish(_db_response(run, part))

    # ---------------------------------------------------------------- dispatch
    route: RouteResult = await _bounded(t_s4, settings.route_timeout_s * 2 + 1,
                                        RouteResult(route="BOTH", source="fallback", note="timeout -> BOTH"))
    if route.source == "fallback" and route.note == "timeout -> BOTH":
        get_trace().step("S4 Route (JEV)", "BOTH", route.note)
    docs_score, chunks, _mode = await _bounded(t_docs, settings.llm_timeout_s, (0.0, [], "none"))
    final_link = route.route != "DOCS" or bool(link.named_dataset)
    if final_link:
        link = await asyncio.to_thread(link_schema, kb, q, session_dataset=None, docs_score=docs_score)
    threshold = float(kb.settings.docs_score_threshold or kb.settings.glossary_cosine_threshold)
    plan = dispatch(route, link, docs_score=docs_score, docs_threshold=threshold, is_internal=kb.is_internal)
    if plan.note.startswith("question names dataset"):
        get_trace().step("Route override", "BOTH", plan.note)
    if final_link:
        detail = link.dataset or (f"term '{link.term}'" if link.term else "")
        if link.kind == "CLARIFY":
            detail = f"term '{link.term}' in {len(link.options)} datasets -> ask user"
        get_trace().step("Dataset decision", link.kind, detail)
    run.route = plan.route

    if plan.action is GateAction.OUT_OF_SCOPE:
        return response(Status.OUT_OF_SCOPE, user_safe_error("oos"), run=run, extras={"docs_score": docs_score})
    if plan.action is GateAction.CLARIFY:
        run.emit(Event(type="clarify", text=plan.clarify_question or "", data={"options": plan.options}))
        return response(Status.CLARIFY, clarify_question=plan.clarify_question, options=plan.options, run=run)

    if plan.route == "DOCS":
        part = await flows.run_documents(kb, q, chunks, docs_score, emit=run.emit, min_score=plan.docs_min_score)
        if not part["answer"]:
            return response(Status.OUT_OF_SCOPE, user_safe_error("oos"), run=run,
                            extras={"docs_score": docs_score, "sources": part["sources"]})
        return await finish(response(Status.OK, _with_sources(part["answer"], part["sources"]), run=run,
                                     extras={"sources": part["sources"], "docs_score": docs_score,
                                             "sections": {"documents": part["answer"]}}))

    dataset_id = plan.dataset
    if plan.route == "BOTH":
        return await finish(await _both(run, kb, q, dataset_id, plan.stripped_question, chunks, docs_score))

    # SQL
    part = await flows.run_database(kb, q, dataset_id, stripped=plan.stripped_question, emit=run.emit,
                                    dataset_label=_label(kb, dataset_id))
    if part.get("cannot_answer_from_tables"):
        docs = await flows.run_documents(kb, q, chunks, docs_score, emit=run.emit)
        if docs["answer"]:
            return await finish(response(Status.OK, _with_sources(docs["answer"], docs["sources"]), run=run,
                                         dataset=dataset_id, extras={"sources": docs["sources"],
                                                                     "sections": {"documents": docs["answer"]}}))
        return response(Status.OUT_OF_SCOPE, user_safe_error("oos"), run=run, dataset=dataset_id)
    resp = _db_response(run, part)
    left = remaining_request_s()
    if (part.get("status") is Status.ERROR and chunks and docs_score >= threshold
            and (left is None or left > min(4.0, settings.llm_timeout_s / 2))):
        get_trace().step("Answer merge", "TRY DOCS", "database part failed; documents are relevant")
        docs = await flows.run_documents(kb, q, chunks, docs_score, emit=run.emit)
        if docs["answer"]:
            return await finish(response(Status.OK, _with_sources(docs["answer"], docs["sources"]), run=run,
                                         dataset=dataset_id, extras={"sources": docs["sources"],
                                                                     "sections": {"documents": docs["answer"]}}))
    docs_sub = str(part.get("docs_subquestion") or "").strip()
    if docs_sub and part.get("status") is Status.OK:
        sub_score, sub_chunks, _ = await flows.retrieve(kb, docs_sub)
        docs = await flows.run_documents(kb, docs_sub, sub_chunks, sub_score, emit=run.emit)
        if docs["answer"]:
            resp = _merge(run, part, docs, dataset_id)
    return await finish(resp)


def _label(kb, dataset_id: str | None) -> str | None:
    if not dataset_id:
        return None
    try:
        ds = next((d for d in (kb.datasets.get("datasets") or []) if d.get("id") == dataset_id), {})
        return str(ds.get("label") or ds.get("name") or dataset_id)
    except Exception:  # noqa: BLE001
        return dataset_id


def _db_response(run: _Run, part: dict[str, Any]) -> dict[str, Any]:
    status = part.get("status") or Status.ERROR
    status = status if isinstance(status, Status) else Status(str(status))
    if status is Status.CLARIFY:
        return response(status, str(part.get("answer") or ""), run=run, dataset=part.get("dataset"),
                        clarify_question=part.get("clarify_question"), sql=part.get("sql") or None,
                        extras={"needs_value": part.get("needs_value")})
    return response(status, str(part.get("answer") or ""), run=run, sql=part.get("sql"), dataset=part.get("dataset"),
                    extras={"row_count": int(part.get("row_count") or 0), "insight": part.get("insight") or "",
                            "docs_subquestion": part.get("docs_subquestion") or "",
                            "sections": {"database": str(part.get("answer") or ""), "insight": part.get("insight") or ""}})


def _merge(run: _Run, sql_part: dict[str, Any], docs: dict[str, Any], dataset_id: str | None) -> dict[str, Any]:
    status = sql_part.get("status") or Status.OK
    status = status if isinstance(status, Status) else Status(str(status))
    parts = [p for p in (str(sql_part.get("answer") or ""), _with_sources(docs["answer"], docs["sources"])) if p]
    return response(status, "\n\n".join(parts), run=run, sql=sql_part.get("sql"), dataset=dataset_id,
                    extras={"sources": docs["sources"], "sql_status": status.value,
                            "row_count": int(sql_part.get("row_count") or 0), "insight": sql_part.get("insight") or "",
                            "sections": {"database": str(sql_part.get("answer") or ""),
                                         "insight": sql_part.get("insight") or "", "documents": docs["answer"]}})


async def _both(run: _Run, kb, q: str, dataset_id: str, stripped: str | None, chunks: list, docs_score: float) -> dict[str, Any]:
    """database and documents in parallel; merged answer. Docs never block the table."""
    settings = kb.settings
    t_sql = asyncio.create_task(flows.run_database(kb, q, dataset_id, stripped=stripped, emit=run.emit,
                                                   dataset_label=_label(kb, dataset_id)))
    t_doc = asyncio.create_task(flows.run_documents(kb, q, chunks, docs_score, emit=run.emit))
    try:
        sql_part = await t_sql
    except RequestDeadlineExceeded:
        docs = await _bounded(t_doc, 0.5, None)
        if docs and docs["answer"]:
            return response(Status.OK, _with_sources(docs["answer"], docs["sources"]), run=run, dataset=dataset_id,
                            extras={"sources": docs["sources"], "sections": {"documents": docs["answer"]}})
        return response(Status.ERROR, TOO_LONG, run=run, dataset=dataset_id)
    docs = await _bounded(t_doc, max(5.0, settings.llm_timeout_s + 5), None) or {
        "answer": "", "sources": [], "s13_rejected": False}
    if not docs["answer"] and not docs.get("s13_rejected"):
        docs_sub = str(sql_part.get("docs_subquestion") or "").strip()
        if docs_sub and (remaining_request_s() is None or remaining_request_s() > 0):
            sub_score, sub_chunks, _ = await flows.retrieve(kb, docs_sub)
            docs = await flows.run_documents(kb, docs_sub, sub_chunks, sub_score, emit=run.emit)
    sql_status = sql_part.get("status")
    if sql_status is Status.NO_ROWS:
        parts = [p for p in (str(sql_part.get("answer") or ""), _with_sources(docs["answer"], docs["sources"])) if p]
        return response(Status.NO_ROWS, "\n\n".join(parts), run=run, sql=sql_part.get("sql"), dataset=dataset_id,
                        extras={"sources": docs["sources"], "sql_status": Status.NO_ROWS.value})
    sql_failed = sql_status is Status.ERROR or (not sql_part.get("cannot_answer_from_tables")
                                                 and sql_status is Status.OK and not sql_part.get("answer"))
    if docs["answer"] and (sql_failed or sql_status is Status.CLARIFY):
        # The documents answered; the table part failed (or needs a value). Show the documents answer
        # and keep the failure out of it. A clarification is added after it, never instead of it.
        get_trace().step("Answer merge", "DOCS", "database part " + ("needs a value" if sql_status is Status.CLARIFY
                                                                     else "failed; documents answer shown"))
        text = _with_sources(docs["answer"], docs["sources"])
        if sql_status is Status.CLARIFY:
            text += "\n\n" + str(sql_part.get("answer") or "")
        return response(Status.OK, text, run=run, dataset=dataset_id,
                        extras={"sources": docs["sources"], "sql_status": str(getattr(sql_status, "value", sql_status)),
                                "sections": {"documents": docs["answer"]}})
    if sql_status is Status.CLARIFY:
        return _db_response(run, sql_part)
    if sql_part.get("cannot_answer_from_tables"):
        if docs["answer"]:
            return response(Status.OK, _with_sources(docs["answer"], docs["sources"]), run=run, dataset=dataset_id,
                            extras={"sources": docs["sources"], "sections": {"documents": docs["answer"]}})
        if (remaining_request_s() or 0.0) <= 0 and remaining_request_s() is not None:
            return response(Status.ERROR, TOO_LONG, run=run, dataset=dataset_id)
        return response(Status.OUT_OF_SCOPE, user_safe_error("oos"), run=run, dataset=dataset_id)
    return _merge(run, sql_part, docs, dataset_id)


def _replay(run: _Run, hit: dict[str, Any]) -> None:
    """Show a cached answer through the same sections as a fresh one."""
    sections = hit.get("sections") or {}
    if hit.get("sql"):
        run.emit(Event(type="sql", section="database", text=str(hit["sql"]), data={"dataset": hit.get("dataset")}))
    if sections.get("database"):
        run.emit(Event(type="table", section="database", text=sections["database"]))
    if sections.get("insight"):
        run.emit(Event(type="replace", section="insight", text=sections["insight"]))
    if sections.get("documents"):
        run.emit(Event(type="replace", section="documents", text=sections["documents"]))
        run.emit(Event(type="sources", section="documents", data={"sources": hit.get("sources") or []}))
    if not sections and hit.get("answer"):
        run.emit(Event(type="table", section="database", text=str(hit["answer"])))


def finish_timeline(question: str, resp: dict[str, Any]) -> dict[str, Any]:
    tr = get_trace()
    status = str(resp.get("status") or "")
    answer = str(resp.get("answer") or resp.get("clarifying_question") or "")
    is_table = bool(re.search(r"(?m)^\s*\|.+\|\s*$", answer))
    detail = (f"table: {int(resp.get('row_count') or 0)} rows" if is_table
              else f"{answer[:140]} | total {tr.latency_ms / 1000:.2f}s llm={tr.llm_calls} db={tr.db_calls}")
    if resp.get("first_answer_ms") is not None:
        detail += f" | first answer {float(resp['first_answer_ms']) / 1000:.2f}s"
    tr.step("Answer", status, detail)
    resp["steps"] = list(tr.steps)
    resp["latency_ms"] = tr.latency_ms
    if os.environ.get("AURIX_TRACE_PRINT", "1").strip().lower() not in {"0", "false", "no", "off"}:
        q = " ".join(str(question).split())[:160]
        print("\n".join([f"[AURIX {tr.request_id[:6]}] Question: {q}", *tr.timeline_lines()]), flush=True)
    return resp


async def ask(question: str, session: dict[str, Any] | None = None) -> AsyncIterator[Event]:
    """Stream one answer. The last event is always type="final" with the response dict."""
    settings = load_settings()
    queue: asyncio.Queue = asyncio.Queue()
    session = session if isinstance(session, dict) else {}

    async def runner() -> None:
        tr = begin_trace(request_deadline_s=settings.request_deadline_s)
        run = _Run(question, session, queue)
        tr.listener = lambda step: run.emit(Event(type="step", data=step))
        try:
            async with asyncio.timeout(settings.request_deadline_s + 1.5):
                resp = await _pipeline(run)
        except (RequestDeadlineExceeded, TimeoutError, asyncio.TimeoutError):
            get_trace().step("Pipeline", "ERROR", "request deadline exceeded")
            resp = response(Status.ERROR, TOO_LONG, run=run)
        except Exception as exc:  # noqa: BLE001
            log.exception("pipeline failure")
            get_trace().step("Pipeline", "ERROR", type(exc).__name__)
            resp = response(Status.ERROR, user_safe_error("error"), run=run)
        finally:
            run.cancel_pending()
        if resp.get("first_answer_ms") is None and not resp.get("cache_hit"):
            resp["first_answer_ms"] = get_trace().latency_ms
        resp = finish_timeline(question, resp)
        tr.listener = None
        queue.put_nowait(final_event(resp))
        telemetry.schedule(question, resp, log_dir=settings.log_dir, enabled=settings.telemetry_enabled)

    task = asyncio.create_task(runner())
    try:
        while True:
            event: Event = await queue.get()
            yield event
            if event.type == "final":
                break
    finally:
        if not task.done():
            task.cancel()


async def answer(question: str, session: dict[str, Any] | None = None) -> dict[str, Any]:
    """Non-streaming convenience: the final response dict."""
    final: dict[str, Any] = {}
    async for event in ask(question, session):
        if event.type == "final":
            final = event.data["response"]
    return final
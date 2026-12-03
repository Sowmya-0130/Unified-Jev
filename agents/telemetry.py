"""Background telemetry — runs after the answer is shown, never adds latency, never changes the answer.

evaluation_agent: code metrics (latency, LLM/DB calls, which gates fired, deadline hits).
critic_agent:     JEV S9 scores (does the answer address the question, is it clear) for OK answers.
Both append one JSON line per request to logs/telemetry.jsonl.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from core.trace import begin_trace
from integrations.jev import get_jev

log = logging.getLogger("aurix.telemetry")
_WRITE_LOCK = threading.Lock()
_PENDING: set[asyncio.Task] = set()


def evaluation_agent(question: str, response: dict[str, Any]) -> dict[str, Any]:
    steps = response.get("steps") or []
    decisions = {s.get("agent"): s.get("decision") for s in steps}
    return {
        "request_id": response.get("request_id"),
        "ts": time.time(),
        "question": " ".join(str(question).split())[:200],
        "status": response.get("status"),
        "route": response.get("route"),
        "dataset": response.get("dataset"),
        "cache_hit": bool(response.get("cache_hit")),
        "latency_ms": response.get("latency_ms"),
        "first_answer_ms": response.get("first_answer_ms"),
        "llm_calls": response.get("llm_calls"),
        "db_calls": response.get("db_calls"),
        "deadline_hit": any(s.get("agent") == "Deadline" for s in steps),
        "s1": decisions.get("S1 Safety (JEV)"),
        "s4": decisions.get("S4 Route (JEV)"),
        "s13": decisions.get("S13 Critic (JEV)"),
        "sql_repairs": sum(1 for s in steps if "repair" in str(s.get("agent", "")).lower()),
        "insight": decisions.get("Insight_Generator (LLM)"),
    }


async def critic_agent(question: str, response: dict[str, Any]) -> dict[str, Any]:
    if str(response.get("status")) != "OK" or response.get("cache_hit"):
        return {}
    answer = str(response.get("answer") or "")
    if not answer:
        return {}
    try:
        return await get_jev().evaluate(question, answer, timeout_s=5.0)
    except Exception as exc:  # noqa: BLE001
        return {"error": type(exc).__name__}


def _write(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK, path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


async def _run(question: str, response: dict[str, Any], log_dir: Path) -> None:
    begin_trace()  # own trace: the request's deadline must not cancel background work
    try:
        record = evaluation_agent(question, response)
        record["critic"] = await critic_agent(question, response)
        await asyncio.to_thread(_write, log_dir / "telemetry.jsonl", record)
    except Exception:  # noqa: BLE001
        log.exception("telemetry failed (ignored)")


def schedule(question: str, response: dict[str, Any], *, log_dir: Path, enabled: bool = True) -> None:
    """Fire-and-forget on the running loop. Keeps a reference so the task is not garbage-collected."""
    if not enabled:
        return
    task = asyncio.get_running_loop().create_task(_run(question, dict(response), log_dir))
    _PENDING.add(task)
    task.add_done_callback(_PENDING.discard)


async def drain(timeout_s: float = 10.0) -> None:
    """Wait for pending telemetry (tests / clean shutdown)."""
    if _PENDING:
        await asyncio.wait(list(_PENDING), timeout=timeout_s)

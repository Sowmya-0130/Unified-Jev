"""Pre-warm: DB pool, LLM client, knowledge embeddings, routing indexes, document index, JEV.

Run once per process (scripts/prewarm.py or the app's startup). A request that arrives before
warm-up has finished waits for it, bounded by the request deadline.
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time

from core.trace import remaining_request_s

log = logging.getLogger("aurix.warmup")
_WARMED = False
_LOCK = threading.Lock()
JEV_OK = True


def is_warm() -> bool:
    return _WARMED


def reset_warm_state() -> None:
    """Tests only."""
    global _WARMED
    _WARMED = False


def warm_sync() -> dict[str, object]:
    """Blocking part of warm-up (safe to call from any thread, runs once)."""
    global _WARMED
    with _LOCK:
        if _WARMED:
            return {"already": True}
        t0 = time.perf_counter()
        report: dict[str, object] = {}
        try:
            from integrations.sql_pool import warm_db_pool

            warm_db_pool()
            report["db_pool"] = "ok"
        except Exception as exc:  # noqa: BLE001
            report["db_pool"] = f"{type(exc).__name__}: {exc}"
        try:
            from integrations.llm import warm_llm_client

            warm_llm_client()
            report["llm"] = "ok"
        except Exception as exc:  # noqa: BLE001
            report["llm"] = f"{type(exc).__name__}: {exc}"
        try:
            from agents.retriever import build_docs_index
            from integrations.knowledge import load_knowledge

            kb = load_knowledge()
            report["embeddings"] = kb.precompute_all_embeddings()
            kb.warm_routing_indexes()
            report["doc_chunks"] = build_docs_index(kb, force=True)
        except Exception as exc:  # noqa: BLE001
            report["knowledge"] = f"{type(exc).__name__}: {exc}"
        report["seconds"] = round(time.perf_counter() - t0, 2)
        _WARMED = True
        log.info("warm-up %s", report)
        return report


async def warm_jev() -> dict[str, object]:
    """Open the JEV connection and confirm S1/S4 answer. Non-fatal: requests stay fail-closed."""
    global JEV_OK
    from integrations.jev import get_jev

    jev = get_jev()
    s1, s4 = await asyncio.gather(jev.safety("ping", timeout_s=5.0), jev.route("ping", "warm-up", timeout_s=5.0))
    JEV_OK = not s1.get("unavailable")
    if not JEV_OK:
        log.error("JEV S1 unavailable at warm-up (%s): questions will be refused until it recovers", s1.get("failure"))
    return {"s1": "ok" if JEV_OK else s1.get("failure"), "s4": s4.get("choice") or s4.get("failure")}


async def ensure_warm() -> bool:
    if _WARMED:
        return True
    left = remaining_request_s()
    try:
        await asyncio.wait_for(asyncio.to_thread(warm_sync), timeout=left if left is not None else None)
    except (TimeoutError, asyncio.TimeoutError):
        log.error("warm-up did not finish within the request deadline")
        return False
    return True

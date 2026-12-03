"""Synchronous entry points (UI, eval, scripts). All work runs on the shared background loop."""
from __future__ import annotations

from typing import Any, Iterator

from core import runtime
from core.models import Event
from core.orchestrator import answer, ask
from core.warmup import is_warm, warm_jev, warm_sync


def warm_runtime(*, with_jev: bool = True) -> dict[str, Any]:
    report = dict(warm_sync())
    if with_jev:
        try:
            report["jev"] = runtime.run(warm_jev(), timeout=15)
        except Exception as exc:  # noqa: BLE001
            report["jev"] = f"{type(exc).__name__}: {exc}"
    return report


def runtime_is_warm() -> bool:
    return is_warm()


def run_pipeline(question: str, *, session: dict[str, Any] | None = None, timeout: float = 60.0) -> dict[str, Any]:
    """Final response dict (same keys as before: status, answer, sql, dataset, options, steps, …)."""
    return runtime.run(answer(question, session), timeout=timeout)


def stream_pipeline(question: str, *, session: dict[str, Any] | None = None) -> Iterator[Event]:
    """Events as they happen: step / status / token / replace / table / sql / sources / clarify / final."""
    return runtime.iterate(ask, question, session)


def clear_cache() -> None:
    from agents.cache import CACHE

    CACHE.clear()


def drain_background(timeout: float = 10.0) -> None:
    """Let background telemetry finish (call before a short-lived script exits)."""
    from agents import telemetry

    try:
        runtime.run(telemetry.drain(timeout), timeout=timeout + 2)
    except Exception:  # noqa: BLE001
        pass

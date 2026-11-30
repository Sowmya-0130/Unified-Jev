"""Hard wall-clock bounds on blocking network / LLM calls."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class AgentTurnTimeout(TimeoutError):
    """Raised when an LLM turn exceeds AURIX_NETWORK_CALL_TIMEOUT_S."""


def network_call_timeout_s() -> float:
    from API_unified import AURIX_NETWORK_CALL_TIMEOUT_S

    return float(AURIX_NETWORK_CALL_TIMEOUT_S)


def run_wall_bounded(fn: Callable[[], T], *, timeout_s: float | None = None) -> T:
    wall = float(timeout_s if timeout_s is not None else network_call_timeout_s())
    wall = max(0.05, wall)
    ex = ThreadPoolExecutor(max_workers=1, thread_name_prefix="aurix_wall")
    fut = ex.submit(fn)
    try:
        return fut.result(timeout=wall)
    except FuturesTimeout:
        fut.cancel()
        raise AgentTurnTimeout(
            f"Network/LLM call exceeded AURIX_NETWORK_CALL_TIMEOUT_S ({wall:.2f}s)"
        )
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
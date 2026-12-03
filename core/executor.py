"""Module-level thread pool — never wrap timed calls in `with ThreadPoolExecutor`."""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from contextvars import copy_context
from typing import Any, Callable, TypeVar

T = TypeVar("T")

# Shared pool; abandoned futures are left to finish in the background after timeout.
_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="aurix")


def get_executor() -> ThreadPoolExecutor:
    return _EXECUTOR


def submit(fn: Callable[..., T], *args: Any, **kwargs: Any) -> Future:
    return _EXECUTOR.submit(fn, *args, **kwargs)


def run_with_timeout(fn: Callable[..., T], timeout_s: float, *args: Any, **kwargs: Any) -> T:
    """Submit and wait up to timeout_s. On timeout: cancel if possible, abandon, raise TimeoutError."""
    ctx = copy_context()
    fut = _EXECUTOR.submit(lambda: ctx.run(fn, *args, **kwargs))
    try:
        return fut.result(timeout=max(0.001, timeout_s))
    except FuturesTimeout as exc:
        fut.cancel()
        raise TimeoutError(f"timed out after {timeout_s}s") from exc

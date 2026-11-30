"""Thread-safe UI progress events (worker → main Streamlit thread)."""
from __future__ import annotations

import queue
from contextvars import ContextVar
from typing import Any

_default: ContextVar[queue.SimpleQueue | None] = ContextVar(
    "aurix_ui_event_queue", default=None
)


def attach_queue(q: queue.SimpleQueue) -> None:
    _default.set(q)


def detach_queue() -> None:
    _default.set(None)


def push_progress(stage: str, partial: dict | None = None) -> None:
    q = _default.get()
    if q is None:
        return
    try:
        q.put_nowait({"kind": "progress", "stage": stage, "partial": partial})
    except Exception:  # noqa: BLE001
        pass


def make_progress_callback(
    user_cb: Any | None = None,
) -> Any:
    def _wrapped(stage: str, partial: dict | None = None) -> None:
        push_progress(stage, partial)
        if user_cb is not None:
            try:
                user_cb(stage, partial)
            except TypeError:
                try:
                    user_cb(stage)
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass

    return _wrapped


def drain_all(q: queue.SimpleQueue) -> list[dict[str, Any]]:
    """Non-blocking drain of all queued UI events."""
    out: list[dict[str, Any]] = []
    while True:
        try:
            out.append(q.get_nowait())
        except queue.Empty:
            break
    return out


def drain_for(q: queue.SimpleQueue, *, timeout_ms: int = 100) -> list[dict[str, Any]]:
    """
    Yield briefly (timeout_ms), then drain with non-blocking get_nowait only.
    Never blocks the Streamlit main thread on queue.get.
    """
    import time

    wait_s = max(0.0, float(timeout_ms) / 1000.0)
    if wait_s:
        time.sleep(wait_s)
    return drain_all(q)

"""Per-request trace via contextvars (survives thread pools when copied)."""
from __future__ import annotations

import time
import uuid
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar

T = TypeVar("T")


@dataclass
class Trace:
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    t0: float = field(default_factory=time.perf_counter)
    llm_calls: int = 0
    db_calls: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)
    llm_log: list[dict[str, Any]] = field(default_factory=list)

    def mark(self, name: str, **fields: Any) -> None:
        self.events.append(
            {"name": name, "t_ms": round((time.perf_counter() - self.t0) * 1000, 1), **fields}
        )

    def record_llm(self, agent: str, **fields: Any) -> None:
        self.llm_calls += 1
        self.llm_log.append({"agent": agent, "n": self.llm_calls, **fields})

    def record_db(self) -> None:
        self.db_calls += 1

    @property
    def latency_ms(self) -> float:
        return round((time.perf_counter() - self.t0) * 1000, 1)


_TRACE: ContextVar[Trace | None] = ContextVar("aurix_trace", default=None)


def begin_trace() -> Trace:
    tr = Trace()
    _TRACE.set(tr)
    return tr


def get_trace() -> Trace:
    tr = _TRACE.get()
    if tr is None:
        tr = begin_trace()
    return tr


def run_in_trace_context(fn: Callable[[], T]) -> T:
    """Run fn in a copy of the *caller's* context (capture before hopping threads)."""
    ctx = copy_context()
    return ctx.run(fn)


def submit_with_trace(pool, fn: Callable[[], T], *args, **kwargs):
    """Submit to a ThreadPoolExecutor while preserving the current Trace contextvar."""
    ctx = copy_context()
    return pool.submit(lambda: ctx.run(fn, *args, **kwargs))

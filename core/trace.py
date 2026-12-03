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
    request_deadline: float | None = None
    llm_calls: int = 0
    db_calls: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)
    llm_log: list[dict[str, Any]] = field(default_factory=list)
    stages_ms: dict[str, float] = field(default_factory=dict)
    _stage_t0: dict[str, float] = field(default_factory=dict)

    steps: list[dict[str, Any]] = field(default_factory=list)
    # Called with every new step (live "thought process" in the UI). Must never raise into callers.
    listener: Callable[[dict[str, Any]], None] | None = None

    def step(self, agent: str, decision: str, detail: str = "", ms: float | None = None) -> None:
        """One human-readable line of the request timeline (who decided what, how long)."""
        entry = {
            "agent": agent,
            "decision": str(decision),
            "detail": " ".join(str(detail).split())[:220],
            "ms": None if ms is None else round(float(ms), 1),
            "t_ms": round((time.perf_counter() - self.t0) * 1000, 1),
        }
        self.steps.append(entry)
        if self.listener is not None:
            try:
                self.listener(dict(entry))
            except Exception:  # noqa: BLE001 - telemetry must never break the request
                pass

    def timeline_lines(self) -> list[str]:
        rid = self.request_id[:6]
        out = []
        for s in self.steps:
            dur = f"{s['ms'] / 1000:5.2f}s" if s.get("ms") is not None else "      "
            line = f"[AURIX {rid}] {s['agent']:<26} {s['decision']:<14} {dur}"
            if s.get("detail"):
                line += f"  {s['detail']}"
            out.append(line)
        return out

    def mark(self, name: str, **fields: Any) -> None:
        self.events.append(
            {"name": name, "t_ms": round((time.perf_counter() - self.t0) * 1000, 1), **fields}
        )

    def stage_begin(self, name: str) -> None:
        self._stage_t0[name] = time.perf_counter()

    def stage_end(self, name: str) -> float:
        t0 = self._stage_t0.pop(name, None)
        if t0 is None:
            return 0.0
        ms = round((time.perf_counter() - t0) * 1000, 1)
        self.stages_ms[name] = self.stages_ms.get(name, 0.0) + ms
        self.mark(f"stage_{name}", dur_ms=ms)
        return ms

    def record_llm(self, agent: str, **fields: Any) -> None:
        self.llm_calls += 1
        self.llm_log.append({"agent": agent, "n": self.llm_calls, **fields})

    def record_db(self) -> None:
        self.db_calls += 1

    @property
    def latency_ms(self) -> float:
        return round((time.perf_counter() - self.t0) * 1000, 1)


_TRACE: ContextVar[Trace | None] = ContextVar("aurix_trace", default=None)


def begin_trace(request_deadline_s: float | None = None) -> Trace:
    deadline = (
        time.monotonic() + max(0.0, float(request_deadline_s))
        if request_deadline_s is not None
        else None
    )
    tr = Trace(request_deadline=deadline)
    _TRACE.set(tr)
    return tr


def get_trace() -> Trace:
    tr = _TRACE.get()
    if tr is None:
        tr = begin_trace()
    return tr


class RequestDeadlineExceeded(TimeoutError):
    """Raised when starting another operation would exceed the request deadline."""


def remaining_request_s() -> float | None:
    deadline = get_trace().request_deadline
    return None if deadline is None else max(0.0, deadline - time.monotonic())


def record_deadline_hit(skipped: str) -> None:
    tr = get_trace()
    if not any(step.get("agent") == "Deadline" for step in tr.steps):
        tr.step("Deadline", "hit", skipped)


def require_request_time(skipped: str) -> float | None:
    remaining = remaining_request_s()
    if remaining is not None and remaining <= 0:
        record_deadline_hit(skipped)
        raise RequestDeadlineExceeded(f"request deadline exceeded before {skipped}")
    return remaining


def run_in_trace_context(fn: Callable[[], T]) -> T:
    """Run fn in a copy of the *caller's* context (capture before hopping threads)."""
    ctx = copy_context()
    return ctx.run(fn)


def submit_with_trace(pool, fn: Callable[[], T], *args, **kwargs):
    """Submit to a ThreadPoolExecutor while preserving the current Trace contextvar."""
    ctx = copy_context()
    return pool.submit(lambda: ctx.run(fn, *args, **kwargs))

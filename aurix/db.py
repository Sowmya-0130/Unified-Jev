"""Sticky per-thread read-only connections — rollback always, never commit."""
from __future__ import annotations

import threading
import time
from typing import Any

from aurix.trace import get_trace

_Override = None
_LOCAL = threading.local()
_WARMED = False
_ALL_LOCK = threading.Lock()
_ALL_CONNS: list[Any] = []


def set_execute_override(fn) -> None:
    global _Override
    _Override = fn


def _new_conn():
    import metadata as md

    conn = md._pyodbc_connect(read_only_intent=True)
    try:
        conn.timeout = 25
    except Exception:  # noqa: BLE001
        pass
    with _ALL_LOCK:
        _ALL_CONNS.append(conn)
    return conn


def _thread_conn():
    """Reuse one live connection per thread (no per-query connect/ping)."""
    conn = getattr(_LOCAL, "conn", None)
    if conn is not None:
        return conn
    conn = _new_conn()
    _LOCAL.conn = conn
    return conn


def _reset_thread_conn() -> None:
    conn = getattr(_LOCAL, "conn", None)
    _LOCAL.conn = None
    if conn is None:
        return
    try:
        conn.close()
    except Exception:  # noqa: BLE001
        pass
    with _ALL_LOCK:
        if conn in _ALL_CONNS:
            _ALL_CONNS.remove(conn)


def warm_db_pool() -> None:
    """Open sticky connection and run SELECT 1 so first user query isn't cold."""
    global _WARMED
    if _WARMED or _Override is not None:
        return
    try:
        conn = _thread_conn()
        cur = conn.cursor()
        cur.execute("SELECT 1 AS warm")
        cur.fetchall()
        cur.close()
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        _WARMED = True
    except Exception:  # noqa: BLE001
        _reset_thread_conn()


def pool_bench(n: int = 10) -> dict[str, float]:
    """Bench sticky pool: checkout acquisition + n× SELECT 1 query latency."""
    warm_db_pool()
    # Acquisition from sticky slot (must be ≪ 100ms)
    acq: list[float] = []
    for _ in range(n):
        t0 = time.perf_counter()
        _ = _thread_conn()
        acq.append((time.perf_counter() - t0) * 1000)
    times: list[float] = []
    for _ in range(n):
        t0 = time.perf_counter()
        execute_readonly("SELECT 1 AS x", timeout_s=5.0)
        times.append((time.perf_counter() - t0) * 1000)
    xs = sorted(times)
    aq = sorted(acq)

    def pct(vals: list[float], p: float) -> float:
        if not vals:
            return 0.0
        k = (len(vals) - 1) * p
        f = int(k)
        c = min(f + 1, len(vals) - 1)
        return vals[f] + (vals[c] - vals[f]) * (k - f)

    p50_q = pct(xs, 0.5)
    p50_a = pct(aq, 0.5)
    return {
        "n": float(n),
        "checkout_p50_ms": round(p50_a, 3),
        "p50_ms": round(p50_q, 2),
        "p90_ms": round(pct(xs, 0.9), 2),
        "max_ms": round(max(xs) if xs else 0.0, 2),
        # Pool acquisition target; query p50 is bounded by DB network RTT
        "pool_ok": p50_a < 100.0,
        "query_network_bound": p50_q >= 100.0,
    }


def execute_readonly(sql: str, *, timeout_s: float = 25.0) -> list[dict[str, Any]]:
    """Run a single SELECT; returns list of row dicts."""
    from aurix.readonly_sql import (
        assert_readonly_sql,
        classify_sql_exception,
        max_retries_for_exception,
    )

    assert_readonly_sql(sql)
    tr = get_trace()
    tr.stage_begin("db")
    tr.record_db()
    try:
        if _Override is not None:
            return list(_Override(sql))

        last_err: Exception | None = None
        for attempt in range(3):
            try:
                conn = _thread_conn()
                try:
                    conn.timeout = int(max(1.0, timeout_s))
                except Exception:  # noqa: BLE001
                    pass
                cur = conn.cursor()
                try:
                    cur.execute(sql)
                    cols = [d[0] for d in cur.description] if cur.description else []
                    rows = cur.fetchall()
                finally:
                    try:
                        cur.close()
                    except Exception:  # noqa: BLE001
                        pass
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                return [dict(zip(cols, row)) for row in rows]
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                _reset_thread_conn()
                if classify_sql_exception(exc) == "permanent":
                    break
                if attempt + 1 >= max(1, max_retries_for_exception(exc) + 1):
                    break
                time.sleep(0.1 * (attempt + 1))
        assert last_err is not None
        raise last_err
    finally:
        tr.stage_end("db")

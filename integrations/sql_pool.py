"""Shared pool of warm read-only connections — rollback always, never commit.

Connections are checked out exclusively for one query and returned afterwards, so any
worker thread reuses a warm connection (no per-thread cold connect). A daemon keepalive
pings idle connections so Azure SQL does not drop them between questions.
"""
from __future__ import annotations

import logging
import os
import queue
import threading
import time
from typing import Any

import pyodbc
from azure.search.documents import SearchClient

from core.config import (
    AZURE_SEARCH_SERVICE_ENDPOINT,
    AZURE_SQL_CONNECTION_TIMEOUT,
    AZURE_SQL_DATABASE,
    AZURE_SQL_DRIVER,
    AZURE_SQL_ENCRYPT,
    AZURE_SQL_MARS_CONNECTION,
    AZURE_SQL_PASSWORD,
    AZURE_SQL_SERVER,
    AZURE_SQL_TRUST_SERVER_CERTIFICATE,
    AZURE_SQL_USERNAME,
    AZURE_SQL_USE_READONLY_INTENT,
    ENTITY_PROBE_QUERY_TIMEOUT_S,
    IN_Name,
    SQL_ODBC_RETRY_BASE_SLEEP_S,
    SQL_QUERY_TIMEOUT_S,
    azure_search_credential,
)
from core.trace import get_trace
from core.executor import run_with_timeout
from core.trace import (
    RequestDeadlineExceeded,
    record_deadline_hit,
    remaining_request_s,
    require_request_time,
)

_Override = None
_WARMED = False
_ALL_LOCK = threading.Lock()
_ALL_CONNS: list[Any] = []
_POOL_MAX = max(1, int(os.environ.get("AURIX_DB_POOL_MAX", "8")))
_POOL_WARM = max(1, min(_POOL_MAX, int(os.environ.get("AURIX_DB_POOL_WARM", "2"))))
_KEEPALIVE_S = max(15.0, float(os.environ.get("AURIX_DB_KEEPALIVE_S", "60")))
_IDLE: "queue.LifoQueue[tuple[Any, float]]" = queue.LifoQueue()
_KEEPALIVE_STARTED = False
_ODBC_LOCK = threading.RLock()
_SEARCH_CLIENT: SearchClient | None = None
_LOG = logging.getLogger("integrations.sql_pool")


def _build_odbc_str(
    *, read_only_intent: bool = False, timeout_s: float | None = None
) -> str:
    connect_timeout = AZURE_SQL_CONNECTION_TIMEOUT
    if timeout_s is not None:
        connect_timeout = max(1, min(connect_timeout, int(timeout_s)))
    parts = [
        f"DRIVER={{{AZURE_SQL_DRIVER}}};",
        f"SERVER={AZURE_SQL_SERVER};",
        f"DATABASE={AZURE_SQL_DATABASE};",
        f"UID={AZURE_SQL_USERNAME};",
        f"PWD={AZURE_SQL_PASSWORD};",
        f"Encrypt={'yes' if AZURE_SQL_ENCRYPT else 'no'};",
        f"TrustServerCertificate={'yes' if AZURE_SQL_TRUST_SERVER_CERTIFICATE else 'no'};",
        f"Connection Timeout={connect_timeout};",
    ]
    if AZURE_SQL_MARS_CONNECTION:
        parts.append("MARS_Connection=Yes;")
    if read_only_intent and AZURE_SQL_USE_READONLY_INTENT:
        parts.append("ApplicationIntent=ReadOnly;")
    return "".join(parts)


def _pyodbc_connect(
    *, read_only_intent: bool = False, attempts: int = 1,
    timeout_s: float | None = None,
):
    last_error: Exception | None = None
    for attempt in range(max(1, attempts)):
        try:
            with _ODBC_LOCK:
                conn = pyodbc.connect(
                    _build_odbc_str(
                        read_only_intent=read_only_intent,
                        timeout_s=timeout_s,
                    ),
                    autocommit=False,
                )
                conn.autocommit = False
                return conn
        except pyodbc.Error as exc:
            last_error = exc
            if attempt + 1 < attempts:
                _LOG.warning("ODBC connect attempt %s/%s failed.", attempt + 1, attempts)
                time.sleep(SQL_ODBC_RETRY_BASE_SLEEP_S * (attempt + 1))
    assert last_error is not None
    raise last_error


def _rollback_quiet(conn: Any) -> None:
    try:
        conn.rollback()
    except Exception:  # noqa: BLE001
        pass


def warm_odbc_connection() -> bool:
    try:
        conn = _pyodbc_connect()
        try:
            conn.cursor().execute("SELECT 1")
            return True
        finally:
            _rollback_quiet(conn)
            conn.close()
    except pyodbc.Error as exc:
        _LOG.debug("ODBC warm failed: %s", exc)
        return False


try:
    if not warm_odbc_connection():
        _LOG.warning("ODBC startup warm-up failed; database calls will retry normally.")
except Exception as exc:  # noqa: BLE001
    _LOG.warning("ODBC startup warm-up failed (%s); continuing.", type(exc).__name__)


def get_search_client() -> SearchClient:
    global _SEARCH_CLIENT
    if _SEARCH_CLIENT is None:
        if not AZURE_SEARCH_SERVICE_ENDPOINT or azure_search_credential is None or not IN_Name:
            raise RuntimeError("Azure Search endpoint, index, or credential is not configured.")
        _SEARCH_CLIENT = SearchClient(
            endpoint=AZURE_SEARCH_SERVICE_ENDPOINT,
            index_name=IN_Name,
            credential=azure_search_credential,
        )
    return _SEARCH_CLIENT


def fetch_dataframe_readonly(sql: str, *, timeout_s: float | None = None):
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as FuturesTimeout

    from integrations.readonly_sql import assert_readonly_sql, classify_sql_exception, max_retries_for_exception

    assert_readonly_sql(sql)
    deadline = max(0.5, float(timeout_s) if timeout_s is not None else SQL_QUERY_TIMEOUT_S)

    def query():
        import pandas as pd

        conn = None
        last_error: Exception | None = None
        retries = max_retries_for_exception
        for attempt in range(2):
            try:
                conn = _pyodbc_connect(read_only_intent=True)
                cursor = conn.cursor()
                try:
                    cursor.execute(sql)
                    rows = cursor.fetchall()
                    columns = [column[0] for column in cursor.description] if cursor.description else []
                finally:
                    cursor.close()
                return pd.DataFrame.from_records(rows, columns=columns)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if classify_sql_exception(exc) == "permanent" or attempt >= retries(exc):
                    break
                time.sleep(SQL_ODBC_RETRY_BASE_SLEEP_S * (attempt + 1))
            finally:
                if conn is not None:
                    _rollback_quiet(conn)
                    conn.close()
                    conn = None
        assert last_error is not None
        raise last_error

    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(query)
    try:
        return future.result(timeout=deadline)
    except FuturesTimeout as exc:
        future.cancel()
        raise TimeoutError(f"SQL query exceeded timeout ({deadline}s)") from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def fetch_dataframe_readonly_probe(sql: str, *, deadline: float | None = None):
    cap = float(ENTITY_PROBE_QUERY_TIMEOUT_S)
    if deadline is not None:
        remaining = float(deadline) - time.perf_counter()
        if remaining < 0.2:
            raise TimeoutError("entity probe wall exhausted")
        cap = min(cap, remaining)
    return fetch_dataframe_readonly(sql, timeout_s=cap)


def set_execute_override(fn) -> None:
    global _Override
    _Override = fn


def _new_conn(timeout_s: float | None = None):
    conn = _pyodbc_connect(read_only_intent=True, timeout_s=timeout_s)
    try:
        conn.timeout = 25
    except Exception:  # noqa: BLE001
        pass
    with _ALL_LOCK:
        _ALL_CONNS.append(conn)
    return conn


def _discard(conn: Any) -> None:
    try:
        conn.close()
    except Exception:  # noqa: BLE001
        pass
    with _ALL_LOCK:
        if conn in _ALL_CONNS:
            _ALL_CONNS.remove(conn)


def _checkout(timeout_s: float | None = None) -> tuple[Any, bool]:
    """Return (connection, is_new). Reuses an idle warm connection when one exists."""
    while True:
        try:
            conn, _idle_since = _IDLE.get_nowait()
        except queue.Empty:
            return _new_conn(timeout_s=timeout_s), True
        if conn in _ALL_CONNS:
            return conn, False


def _checkin(conn: Any) -> None:
    """Return a healthy connection to the pool (rolled back); drop extras beyond the cap."""
    _rollback_quiet(conn)
    if _IDLE.qsize() >= _POOL_MAX:
        _discard(conn)
        return
    _IDLE.put((conn, time.monotonic()))


def _keepalive_loop() -> None:
    while True:
        time.sleep(_KEEPALIVE_S)
        batch: list[tuple[Any, float]] = []
        while True:
            try:
                batch.append(_IDLE.get_nowait())
            except queue.Empty:
                break
        for conn, idle_since in batch:
            if time.monotonic() - idle_since < _KEEPALIVE_S / 2:
                _IDLE.put((conn, idle_since))
                continue
            try:
                cur = conn.cursor()
                cur.execute("SELECT 1")
                cur.fetchall()
                cur.close()
                _checkin(conn)
            except Exception:  # noqa: BLE001
                _discard(conn)


def _start_keepalive() -> None:
    global _KEEPALIVE_STARTED
    if _KEEPALIVE_STARTED:
        return
    _KEEPALIVE_STARTED = True
    threading.Thread(target=_keepalive_loop, name="aurix-db-keepalive", daemon=True).start()


def pool_size() -> dict[str, int]:
    with _ALL_LOCK:
        total = len(_ALL_CONNS)
    return {"open": total, "idle": _IDLE.qsize()}


def warm_db_pool() -> None:
    """Open AURIX_DB_POOL_WARM connections and run SELECT 1 so user queries never connect cold."""
    global _WARMED
    if _WARMED or _Override is not None:
        return
    try:
        request_remaining = require_request_time("database warmup")
        budget = min(
            SQL_QUERY_TIMEOUT_S,
            request_remaining if request_remaining is not None else SQL_QUERY_TIMEOUT_S,
        )
        warmed: list[Any] = []
        for _ in range(_POOL_WARM):
            conn = _new_conn(timeout_s=budget)
            try:
                cur = conn.cursor()
                cur.execute("SELECT 1 AS warm")
                cur.fetchall()
                cur.close()
                warmed.append(conn)
            except Exception:  # noqa: BLE001
                _discard(conn)
                raise
        for conn in warmed:
            _checkin(conn)
        _start_keepalive()
        _WARMED = True
    except RequestDeadlineExceeded:
        raise
    except Exception as exc:  # noqa: BLE001
        _LOG.warning("DB pool warm-up failed (%s); queries will connect on demand.", type(exc).__name__)


def pool_bench(n: int = 10) -> dict[str, float]:
    """Bench sticky pool: checkout acquisition + n× SELECT 1 query latency."""
    warm_db_pool()
    # Acquisition from the warm pool (must be << 100ms)
    acq: list[float] = []
    for _ in range(n):
        t0 = time.perf_counter()
        conn, _new = _checkout()
        acq.append((time.perf_counter() - t0) * 1000)
        _checkin(conn)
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
    from integrations.readonly_sql import (
        assert_readonly_sql,
        classify_sql_exception,
        max_retries_for_exception,
    )

    assert_readonly_sql(sql)
    tr = get_trace()
    request_remaining = require_request_time("SQL query")
    budget = max(0.001, float(timeout_s))
    if request_remaining is not None:
        budget = min(budget, request_remaining)
    deadline = time.perf_counter() + budget
    active_cursor: list[Any] = []
    cursor_lock = threading.Lock()
    tr.stage_begin("db")
    tr.record_db()

    def _execute() -> list[dict[str, Any]]:
        def _remaining() -> float:
            left = deadline - time.perf_counter()
            request_left = remaining_request_s()
            if request_left is not None:
                if request_left <= 0:
                    record_deadline_hit("SQL query")
                    raise RequestDeadlineExceeded("request deadline exceeded before SQL query")
                left = min(left, request_left)
            if left <= 0:
                raise TimeoutError(f"SQL query exceeded timeout ({budget}s)")
            return left

        if _Override is not None:
            _remaining()
            query_t0 = time.perf_counter()
            rows = list(_Override(sql))
            tr.mark(
                "db_timing",
                connect_ms=0.0,
                query_ms=round((time.perf_counter() - query_t0) * 1000, 1),
                rows=len(rows),
            )
            return rows

        last_err: Exception | None = None
        for attempt in range(3):
            remaining = _remaining()
            conn = None
            try:
                connect_t0 = time.perf_counter()
                conn, is_new_connection = _checkout(timeout_s=remaining)
                connect_ms = (
                    (time.perf_counter() - connect_t0) * 1000
                    if is_new_connection
                    else 0.0
                )
                try:
                    conn.timeout = int(max(1.0, remaining))
                except Exception:  # noqa: BLE001
                    pass
                cur = conn.cursor()
                with cursor_lock:
                    active_cursor.append(cur)
                query_t0 = time.perf_counter()
                try:
                    cur.execute(sql)
                    cols = [d[0] for d in cur.description] if cur.description else []
                    rows = cur.fetchall()
                    query_ms = (time.perf_counter() - query_t0) * 1000
                finally:
                    with cursor_lock:
                        if cur in active_cursor:
                            active_cursor.remove(cur)
                    try:
                        cur.close()
                    except Exception:  # noqa: BLE001
                        pass
                _checkin(conn)
                conn = None
                tr.mark(
                    "db_timing",
                    connect_ms=round(connect_ms, 1),
                    query_ms=round(query_ms, 1),
                    rows=len(rows),
                )
                return [dict(zip(cols, row)) for row in rows]
            except RequestDeadlineExceeded:
                raise
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if conn is not None:
                    _discard(conn)  # never return a connection that just failed
                    conn = None
                if classify_sql_exception(exc) == "permanent":
                    break
                if attempt + 1 >= max(1, max_retries_for_exception(exc) + 1):
                    break
                time.sleep(min(0.1 * (attempt + 1), _remaining()))
        assert last_err is not None
        raise last_err

    try:
        return run_with_timeout(_execute, budget)
    except TimeoutError:
        with cursor_lock:
            cur = active_cursor[0] if active_cursor else None
        if cur is not None:
            try:
                cur.cancel()
            except Exception as exc:  # noqa: BLE001
                _LOG.warning("Failed to cancel timed-out SQL query (%s).", type(exc).__name__)
        raise
    finally:
        tr.stage_end("db")


async def aexecute_readonly(sql: str, *, timeout_s: float | None = None) -> list[dict[str, Any]]:
    """Async entry point: runs the pooled, read-only query on a worker thread (trace context kept)."""
    import asyncio

    return await asyncio.to_thread(execute_readonly, sql, timeout_s=25.0 if timeout_s is None else timeout_s)

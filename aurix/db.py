"""Sticky per-thread read-only connections — rollback always, never commit."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

import pyodbc
from azure.search.documents import SearchClient

from aurix.config import (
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
from aurix.trace import get_trace

_Override = None
_LOCAL = threading.local()
_WARMED = False
_ALL_LOCK = threading.Lock()
_ALL_CONNS: list[Any] = []
_ODBC_LOCK = threading.RLock()
_SEARCH_CLIENT: SearchClient | None = None
_LOG = logging.getLogger("aurix.db")


def _build_odbc_str(*, read_only_intent: bool = False) -> str:
    parts = [
        f"DRIVER={{{AZURE_SQL_DRIVER}}};",
        f"SERVER={AZURE_SQL_SERVER};",
        f"DATABASE={AZURE_SQL_DATABASE};",
        f"UID={AZURE_SQL_USERNAME};",
        f"PWD={AZURE_SQL_PASSWORD};",
        f"Encrypt={'yes' if AZURE_SQL_ENCRYPT else 'no'};",
        f"TrustServerCertificate={'yes' if AZURE_SQL_TRUST_SERVER_CERTIFICATE else 'no'};",
        f"Connection Timeout={AZURE_SQL_CONNECTION_TIMEOUT};",
    ]
    if AZURE_SQL_MARS_CONNECTION:
        parts.append("MARS_Connection=Yes;")
    if read_only_intent and AZURE_SQL_USE_READONLY_INTENT:
        parts.append("ApplicationIntent=ReadOnly;")
    return "".join(parts)


def _pyodbc_connect(*, read_only_intent: bool = False, attempts: int = 1):
    last_error: Exception | None = None
    for attempt in range(max(1, attempts)):
        try:
            with _ODBC_LOCK:
                conn = pyodbc.connect(
                    _build_odbc_str(read_only_intent=read_only_intent),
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

    from aurix.readonly_sql import assert_readonly_sql, classify_sql_exception, max_retries_for_exception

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


def _new_conn():
    conn = _pyodbc_connect(read_only_intent=True)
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
            try:
                connect_t0 = time.perf_counter()
                is_new_connection = getattr(_LOCAL, "conn", None) is None
                conn = _thread_conn()
                connect_ms = (
                    (time.perf_counter() - connect_t0) * 1000
                    if is_new_connection
                    else 0.0
                )
                try:
                    conn.timeout = int(max(1.0, timeout_s))
                except Exception:  # noqa: BLE001
                    pass
                cur = conn.cursor()
                query_t0 = time.perf_counter()
                try:
                    cur.execute(sql)
                    cols = [d[0] for d in cur.description] if cur.description else []
                    rows = cur.fetchall()
                    query_ms = (time.perf_counter() - query_t0) * 1000
                finally:
                    try:
                        cur.close()
                    except Exception:  # noqa: BLE001
                        pass
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                tr.mark(
                    "db_timing",
                    connect_ms=round(connect_ms, 1),
                    query_ms=round(query_ms, 1),
                    rows=len(rows),
                )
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

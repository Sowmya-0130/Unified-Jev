## SQL
# ── Windows ODBC + OpenBLAS fix (I-10) ─────────────────────────────────────
# On Windows, numpy's OpenBLAS DLLs (loaded when pandas is first imported)
# corrupt the ODBC Driver Manager state unless the ODBC driver DLL is already
# loaded first.  Pre-loading it here via ctypes is the earliest hook available
# when metadata.py is the first project module to load.  If a caller imports
# pandas BEFORE metadata, this call runs too late and pyodbc.connect() will
# still return HY000; the only fix in that case is to call
#   ctypes.windll.LoadLibrary("msodbcsql18.dll")
# in the caller's entry point, before any numpy/pandas import.
import ctypes as _ctypes
try:
    _ctypes.windll.LoadLibrary("msodbcsql18.dll")
except (AttributeError, OSError):
    pass  # non-Windows or driver not installed

import logging
import threading
import time
from pathlib import Path
from typing import Callable, TypeVar

import pyodbc
from azure.search.documents import SearchClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool

from API_unified import *

_log = logging.getLogger(__name__)
_odbc_lock = threading.RLock()
T = TypeVar("T")


search_client = SearchClient(
    endpoint=AZURE_SEARCH_SERVICE_ENDPOINT,
    index_name=IN_Name,
    credential=azure_search_credential,
)
                            
# Parameters — from .env via API_unified (AZURE_SQL_*)
server = AZURE_SQL_SERVER
database = AZURE_SQL_DATABASE
username = AZURE_SQL_USERNAME
password = AZURE_SQL_PASSWORD
driver = AZURE_SQL_DRIVER
encoding = "ISO-8859-1"
category_name = AZURE_SQL_SCHEMA
#hr
def _build_odbc_str(*, read_only_intent: bool = False) -> str:
    """Build fresh ODBC string from current .env-backed vars (password special chars safe)."""
    encrypt = "yes" if AZURE_SQL_ENCRYPT else "no"
    trust = "yes" if AZURE_SQL_TRUST_SERVER_CERTIFICATE else "no"
    parts = [
        f"DRIVER={{{driver}}};",
        f"SERVER={server};",
        f"DATABASE={database};",
        f"UID={username};",
        f"PWD={password};",
        f"Encrypt={encrypt};",
        f"TrustServerCertificate={trust};",
        f"Connection Timeout={AZURE_SQL_CONNECTION_TIMEOUT};",
    ]
    if AZURE_SQL_MARS_CONNECTION:
        parts.append("MARS_Connection=Yes;")
    if read_only_intent and AZURE_SQL_USE_READONLY_INTENT:
        parts.append("ApplicationIntent=ReadOnly;")
    return "".join(parts)


def _pyodbc_connect(*, read_only_intent: bool = False, attempts: int = 1):
    """Direct ODBC connect (single attempt by default — outer layers own retry loops).

    Always returns a connection with autocommit=False. Callers must rollback()
    (never commit) before close — Azure SQL access is read-only.
    """
    last_err: Exception | None = None
    tries = max(1, attempts)
    for attempt in range(tries):
        try:
            with _odbc_lock:
                conn = pyodbc.connect(
                    _build_odbc_str(read_only_intent=read_only_intent),
                    autocommit=False,
                )
                try:
                    conn.autocommit = False
                except Exception:  # noqa: BLE001
                    pass
                return conn
        except pyodbc.Error as exc:
            last_err = exc
            if tries > 1:
                _log.warning("ODBC connect attempt %s/%s failed: %s", attempt + 1, tries, exc)
                time.sleep(0.75 * (attempt + 1))
    assert last_err is not None
    raise last_err


def _rollback_quiet(conn) -> None:
    try:
        conn.rollback()
    except Exception:  # noqa: BLE001
        pass


# NullPool = new physical connection per checkout (avoids stale ODBC pool after graphrag)
def _engine_creator():
    return _pyodbc_connect(read_only_intent=False)


def _create_sql_engine():
    return create_engine(
        "mssql+pyodbc://",
        creator=_engine_creator,
        poolclass=NullPool,
    )


engine = _create_sql_engine()

# ── Eagerly open one pyodbc connection at module-load time ──────────────────
# numpy/OpenBLAS (loaded by pandas) can corrupt the Windows ODBC Driver
# Manager's DLL state if no pyodbc connection has been established first (I-10).
# This one-shot warm-up must fire before any `import pandas` in the caller;
# it is intentionally silent on failure — the app will still start and the
# first real query will retry via fetch_dataframe_readonly's retry loop.
try:
    with _odbc_lock:
        _w = _pyodbc_connect(read_only_intent=False)
        try:
            _w.cursor().execute("SELECT 1")
        finally:
            _rollback_quiet(_w)
            _w.close()
    _log.debug("metadata: module-level ODBC warm-up succeeded")
except pyodbc.Error as _warm_exc:
    _log.warning(
        "metadata: module-level ODBC warm-up failed (%s) — "
        "DB may be unreachable at import time; queries will retry normally.",
        _warm_exc,
    )
except Exception as _warm_exc:  # noqa: BLE001  (e.g. bad conn-string on first deploy)
    _log.warning(
        "metadata: module-level ODBC warm-up unexpected error (%s: %s) — continuing.",
        type(_warm_exc).__name__,
        _warm_exc,
    )


def warm_odbc_connection() -> bool:
    """Lightweight ping; returns True on success (optional at startup)."""
    try:
        with _odbc_lock:
            conn = _pyodbc_connect(read_only_intent=False)
            try:
                conn.cursor().execute("SELECT 1")
                return True
            finally:
                _rollback_quiet(conn)
                conn.close()
    except pyodbc.Error as exc:
        _log.debug("ODBC warm failed: %s", exc)
        return False


# --- SQL error classification (moved from sql_pipeline.py) ---
PERMANENT_SQL_MARKERS: tuple[str, ...] = (
    "40515",
    "(207)",
    "207)",
    "(208)",
    "208)",
    "(102)",
    "102)",
    "(229)",
    "229)",
)


TRANSIENT_SQL_MARKERS: tuple[str, ...] = (
    "1205",
    "deadlock",
    "connection reset",
    "timeout",
    "08s01",
    "40197",
    "40613",
)


def classify_sql_exception(exc: BaseException | str) -> str:
    text = str(exc).lower()
    for m in PERMANENT_SQL_MARKERS:
        if m.lower() in text:
            return "permanent"
    for m in TRANSIENT_SQL_MARKERS:
        if m.lower() in text:
            return "transient"
    return "unknown"


def max_retries_for_exception(exc: BaseException | str) -> int:
    return 0 if classify_sql_exception(exc) == "permanent" else 1


def _fetch_dataframe_readonly_inner(sql: str):
    """Run ODBC read loop (used under SQL_QUERY_TIMEOUT_S wall clock cap).

    autocommit=False; always rollback() in finally; never commit().
    """
    import pandas as pd

    from aurix.readonly_sql import assert_readonly_sql

    assert_readonly_sql(sql)

    last_err: Exception | None = None
    max_try = 1
    for attempt in range(max_try):
        conn = None
        try:
            conn = _pyodbc_connect(read_only_intent=True)
            cursor = conn.cursor()
            try:
                cursor.execute(sql)
                rows = cursor.fetchall()
                columns = [col[0] for col in cursor.description] if cursor.description else []
            finally:
                try:
                    cursor.close()
                except Exception:  # noqa: BLE001
                    pass
            return pd.DataFrame.from_records(rows, columns=columns)
        except Exception as exc:  # noqa: BLE001
            if isinstance(exc, TimeoutError):
                raise
            last_err = exc
            try:
                from jev_trace import bump_sql_attempt

                bump_sql_attempt()
            except ImportError:
                pass
            max_try = max(1, attempt + 1 + max_retries_for_exception(exc))
            if classify_sql_exception(exc) == "permanent":
                break
            _log.warning("read_sql attempt %s/%s failed: %s", attempt + 1, max_try, exc)
            if attempt + 1 < max_try:
                try:
                    from API_unified import SQL_ODBC_RETRY_BASE_SLEEP_S

                    base = float(SQL_ODBC_RETRY_BASE_SLEEP_S)
                except Exception:  # noqa: BLE001
                    base = 0.25
                time.sleep(base * (attempt + 1))
        finally:
            if conn is not None:
                _rollback_quiet(conn)
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass
    assert last_err is not None
    raise last_err


def fetch_dataframe_readonly(sql: str, *, timeout_s: float | None = None):
    """
    Read-only SELECT; hard-capped by timeout_s or SQL_QUERY_TIMEOUT_S.
    Probes pass a shorter timeout_s (ENTITY_PROBE_QUERY_TIMEOUT_S).
    """
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as FuturesTimeout

    from API_unified import SQL_QUERY_TIMEOUT_S as _sql_deadline_s

    using_default = timeout_s is None
    deadline = max(0.5, float(timeout_s) if timeout_s is not None else float(_sql_deadline_s))
    pool = ThreadPoolExecutor(max_workers=1)
    fut = pool.submit(_fetch_dataframe_readonly_inner, sql)
    try:
        return fut.result(timeout=deadline)
    except FuturesTimeout as exc:
        if hasattr(fut, "cancel"):
            fut.cancel()
        if hasattr(pool, "shutdown"):
            pool.shutdown(wait=False, cancel_futures=True)
        if using_default:
            msg = f"SQL query exceeded SQL_QUERY_TIMEOUT_S ({deadline}s)"
        else:
            msg = f"SQL query exceeded timeout ({deadline}s)"
        raise TimeoutError(msg) from exc
    finally:
        if hasattr(pool, "shutdown") and not getattr(pool, "_shutdown", False):
            pool.shutdown(wait=False, cancel_futures=True)


def fetch_dataframe_readonly_probe(sql: str, *, deadline: float | None = None):
    """
    Probe-only fetch: min(ENTITY_PROBE_QUERY_TIMEOUT_S, remaining wall to deadline).
    """
    import time

    from API_unified import ENTITY_PROBE_QUERY_TIMEOUT_S

    cap = float(ENTITY_PROBE_QUERY_TIMEOUT_S)
    if deadline is not None:
        remaining = float(deadline) - time.perf_counter()
        if remaining < 0.2:
            raise TimeoutError("entity probe wall exhausted")
        cap = min(cap, remaining)
    return fetch_dataframe_readonly(sql, timeout_s=cap)


def recreate_sql_engine() -> None:
    """Replace the global Engine after dispose (SQLAlchemy engines are not reusable post-dispose)."""
    global engine
    try:
        engine.dispose(close=True)
    except Exception as exc:  # noqa: BLE001
        _log.debug("engine.dispose failed: %s", exc)
    engine = _create_sql_engine()


def dispose_sql_engine() -> None:
    """Release ODBC handles and rebuild engine (required on Windows after heavy introspection)."""
    recreate_sql_engine()


def run_sql_with_retry(operation: Callable[[], T], *, attempts: int | None = None) -> T:
    """Single operation call — retries live inside fetch_dataframe_readonly only."""
    return operation()

# Step 2: Fetch tables from the specified schema dynamically
def get_schema_tables(engine, schema_name):
    inspector = inspect(engine)
    tables = inspector.get_table_names(schema=schema_name)
    
    schema_details = ""
    for table_name in tables:
        columns = inspector.get_columns(table_name, schema=schema_name)
        schema = (
            f'schema = "{schema_name}", '
            f'table_name = "[{schema_name}].[{table_name}]", '
            f"{table_name}_table = Table(\n"
        )
        for column in columns:
            col_name = column['name']
            col_type = column['type']
            primary_key = "primary_key=True" if column.get("primary_key", False) else ""
            nullable = "nullable=False" if not column["nullable"] else ""
            schema += f'    Column("{col_name}", {col_type}, {primary_key} {nullable}),\n'
        schema = schema.rstrip(',\n')  # Remove the last comma and newline
        schema += "\n)\n\n"
        schema_details += schema

    return schema_details

# Loaded on demand via ensure_table_schemas_loaded() (fast Streamlit first paint).
all_table_schemas: str = ""


def _schema_cache_path() -> Path:
    return Path(SQL_SCHEMA_CACHE_PATH)


def _read_schema_cache() -> str | None:
    if not SQL_SCHEMA_CACHE_ENABLED:
        return None
    path = _schema_cache_path()
    if not path.is_file():
        return None
    age = time.time() - path.stat().st_mtime
    if age > SQL_SCHEMA_CACHE_MAX_AGE_SEC:
        return None
    try:
        text = path.read_text(encoding="utf-8")
        return text if text.strip() else None
    except OSError as exc:
        _log.warning("Could not read SQL schema cache %s: %s", path, exc)
        return None


def _write_schema_cache(text: str) -> None:
    if not SQL_SCHEMA_CACHE_ENABLED or not text.strip():
        return
    path = _schema_cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        _log.warning("Could not write SQL schema cache %s: %s", path, exc)


def ensure_table_schemas_loaded(*, live: bool = True) -> str:
    """Fetch SQL table metadata once per process (optional disk cache)."""
    global all_table_schemas
    if all_table_schemas:
        return all_table_schemas

    cached = _read_schema_cache()
    if cached is not None:
        all_table_schemas = cached
        _log.info("SQL schemas loaded from cache (%s chars)", len(all_table_schemas))
        return all_table_schemas

    if not SQL_SCHEMA_FORCE_LIVE_REFRESH:
        stale = _read_schema_cache_ignore_age()
        if stale is not None:
            all_table_schemas = stale
            _log.info(
                "SQL schemas loaded from stale cache (%s chars); "
                "set SQL_SCHEMA_FORCE_LIVE_REFRESH=true to refresh via ODBC",
                len(all_table_schemas),
            )
            return all_table_schemas

    if not live:
        _log.info("Skipping live SQL introspection (cache miss; live=False).")
        return all_table_schemas

    try:
        all_table_schemas = get_schema_tables(engine, category_name)
        _write_schema_cache(all_table_schemas)
        recreate_sql_engine()
    except Exception as _schema_err:  # noqa: BLE001
        _log.error("SQL schema introspection failed: %s", _schema_err)
        # Stale cache beats empty schema when ODBC blips (common on Windows after long runs).
        stale = _read_schema_cache_ignore_age()
        if stale is not None:
            all_table_schemas = stale
            _log.warning("Using stale SQL schema cache after introspection failure")
        else:
            all_table_schemas = ""
        dispose_sql_engine()
    return all_table_schemas


def _read_schema_cache_ignore_age() -> str | None:
    path = _schema_cache_path()
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
        return text if text.strip() else None
    except OSError:
        return None
# Eryl / semantic hints: Vector_Data, Web_Search_Data from API_unified / .env

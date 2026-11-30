"""Pooled read-only SQL — rollback always, never commit, count DB calls."""
from __future__ import annotations

import time
from typing import Any

from aurix.trace import get_trace

_Override = None


def set_execute_override(fn) -> None:
    global _Override
    _Override = fn


def execute_readonly(sql: str, *, timeout_s: float = 25.0) -> list[dict[str, Any]]:
    """Run a single SELECT; returns list of row dicts."""
    from sql_safety import assert_readonly_sql

    assert_readonly_sql(sql)
    tr = get_trace()
    tr.record_db()
    if _Override is not None:
        return list(_Override(sql))

    import metadata as md
    from sql_pipeline import classify_sql_exception, max_retries_for_exception

    last_err: Exception | None = None
    attempts = 1
    for attempt in range(max(1, attempts)):
        conn = None
        try:
            conn = md._pyodbc_connect(read_only_intent=True)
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
            return [dict(zip(cols, row)) for row in rows]
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            attempts = max(1, attempt + 1 + max_retries_for_exception(exc))
            if classify_sql_exception(exc) == "permanent":
                break
            time.sleep(0.25 * (attempt + 1))
        finally:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass
    assert last_err is not None
    raise last_err

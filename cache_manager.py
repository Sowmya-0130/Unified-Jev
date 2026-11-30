"""Persistent semantic answer cache (question hash + schema version)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

_WRITE_LOCK = threading.Lock()
_SCHEMA_READY = False
_SCHEMA_LOCK = threading.Lock()


def _enabled() -> bool:
    from API_unified import SEMANTIC_CACHE_ENABLED

    return bool(SEMANTIC_CACHE_ENABLED)


def _db_path() -> Path:
    from API_unified import SEMANTIC_CACHE_DB_PATH

    raw = (SEMANTIC_CACHE_DB_PATH or "").strip()
    if raw:
        return Path(raw)
    return Path(__file__).resolve().parent / ".aurix" / "semantic_cache.sqlite"


def reset_connection_state() -> None:
    """Test hook: drop cached schema flag (connections are not pooled)."""
    global _SCHEMA_READY
    with _SCHEMA_LOCK:
        _SCHEMA_READY = False


def _normalize_question(question: str) -> str:
    try:
        from question_sql_normalize import normalize_question_for_sql

        return normalize_question_for_sql(question or "").strip()
    except Exception:  # noqa: BLE001
        return (question or "").strip()


def _normalize_cache_question(question: str) -> str:
    import re

    q = _normalize_question(question).lower()
    q = re.sub(r"[^\w\s]", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def cache_key(question: str, schema_version: str) -> str:
    norm = _normalize_cache_question(question)
    blob = f"{norm}|{schema_version}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _ensure_schema(conn: sqlite3.Connection) -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    with _SCHEMA_LOCK:
        if _SCHEMA_READY:
            return
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS semantic_cache (
                cache_key TEXT PRIMARY KEY,
                question_norm TEXT NOT NULL,
                schema_version TEXT NOT NULL,
                payload TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
            """
        )
        conn.commit()
        _SCHEMA_READY = True


@contextmanager
def _db_session() -> Iterator[sqlite3.Connection]:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(path),
        timeout=2.0,
        check_same_thread=False,
        isolation_level=None,
    )
    try:
        conn.execute("PRAGMA busy_timeout=2000")
        _ensure_schema(conn)
        yield conn
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass


def _ttl_seconds() -> float:
    from API_unified import SEMANTIC_CACHE_TTL_HOURS

    hours = float(SEMANTIC_CACHE_TTL_HOURS)
    if hours <= 0:
        return 0.0
    return hours * 3600.0


def _is_stale(updated_at: float) -> bool:
    ttl = _ttl_seconds()
    if ttl <= 0:
        return True
    return (time.time() - float(updated_at)) > ttl


def lookup(question: str) -> dict[str, Any] | None:
    if not _enabled() or not (question or "").strip():
        return None
    from jev_s3_cache_version import current_s3_cache_version

    ver = current_s3_cache_version()
    key = cache_key(question, ver)
    try:
        with _db_session() as conn:
            row = conn.execute(
                "SELECT payload, updated_at FROM semantic_cache WHERE cache_key = ? AND schema_version = ?",
                (key, ver),
            ).fetchone()
            if not row:
                return None
            updated_at = float(row[1])
            if _is_stale(updated_at):
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    conn.execute(
                        "DELETE FROM semantic_cache WHERE cache_key = ?",
                        (key,),
                    )
                    conn.commit()
                except Exception:  # noqa: BLE001
                    try:
                        conn.rollback()
                    except Exception:  # noqa: BLE001
                        pass
                return None
            data = json.loads(row[0])
        if not isinstance(data, dict):
            return None
        out = dict(data)
        out["semantic_cache_hit"] = True
        return out
    except Exception:  # noqa: BLE001
        return None


def _cacheable_terminations() -> frozenset[str]:
    """Only successful grounded answers may be cached."""
    return frozenset(
        {
            "pipeline_sql_template",
            "pipeline_sql_completed",
            "pipeline_semantic_completed",
        }
    )


def _terminations_never_cache() -> frozenset[str]:
    return frozenset(
        {
            "pipeline_sql_no_rows",
            "pipeline_sql_entity_not_found",
            "pipeline_sql_exit",
            "request_timeout",
            "pipeline_sql_honest_template",
            "safety_blocked",
            "safety_jev_unavailable",
            "pipeline_unexpected_error",
            "jev_s2_clarity_block",
            "sql_schema_exhausted",
            "sql_fast_fail",
            "sql_max_repair_rounds",
            "sql_intent_mismatch",
        }
    )


_FAILURE_ANSWER_MARKERS = (
    "no matching data",
    "no matching rows",
    "couldn't find the exact data",
    "could not find enough information",
    "try again",
)


def _looks_like_failure_answer(text: str) -> bool:
    low = (text or "").strip().lower()
    if not low:
        return True
    return any(m in low for m in _FAILURE_ANSWER_MARKERS)


def _looks_like_id_count_dump(text: str) -> bool:
    """Order-id + tiny count prose — not a revenue/amount answer (Cycle 76)."""
    import re

    low = (text or "").strip()
    if not low:
        return False
    # e.g. "O1001: 1" / "Here's what I found:\n\nO1001: 1"
    return bool(
        re.search(
            r"(?i)\bO?\d{3,}\s*:\s*\d+\b",
            low,
        )
        and len(re.findall(r"\d", low)) <= 12
        and "revenue" not in low.lower()
        and "total" not in low.lower()
    )


def _question_wants_metric_answer(question: str) -> bool:
    import re

    q = (question or "").lower()
    if re.search(r"\b(how many|number of|count of)\b", q):
        return False
    return bool(
        re.search(
            r"\b(revenue|total amount|amount spent|highest|total sales|"
            r"total revenue|spent on)\b",
            q,
        )
    )


def should_store(
    response: dict,
    *,
    termination_reason: str | None,
    question: str | None = None,
) -> bool:
    if response.get("semantic_cache_hit") or response.get("jev_cache_hit"):
        return False
    reason = str(termination_reason or "").strip()
    if reason in _terminations_never_cache():
        return False
    if reason not in _cacheable_terminations():
        return False
    fa = response.get("final_answer") or {}
    qa = str(response.get("query_answer") or fa.get("query_answer") or "").strip()
    la = str(response.get("llm_answer") or fa.get("llm_answer") or "").strip()
    if not (qa or la):
        return False
    if _looks_like_failure_answer(qa) and not la:
        return False
    if _looks_like_failure_answer(qa) and _looks_like_failure_answer(la):
        return False
    q = (question or "").strip() or str(response.get("user_question") or "").strip()
    body = qa or la
    # Never cache id+count dumps for revenue/highest questions (poison HIT).
    if q and _question_wants_metric_answer(q) and _looks_like_id_count_dump(body):
        return False
    # Never cache Format-Auditor-invalid answers when we have rows payload.
    payload = str(
        response.get("sql_result")
        or response.get("result_payload")
        or fa.get("sql_result")
        or ""
    ).strip()
    if q and payload and body:
        try:
            from format_auditor import audit_answer_format

            fmt = audit_answer_format(
                question=q, answer=body, result_payload=payload, use_llm=False
            )
            if fmt.get("is_valid") is False:
                return False
        except Exception:  # noqa: BLE001
            pass
    return True


def purge_disk_cache() -> None:
    """Delete on-disk semantic cache files and clear all rows."""
    clear_all()
    candidates: list[Path] = []
    try:
        candidates.append(_db_path())
    except Exception:  # noqa: BLE001
        pass
    root = Path(__file__).resolve().parent
    candidates.extend(
        [
            root / ".aurix" / "semantic_cache.sqlite",
            root / ".cache" / "semantic_cache.db",
            root / ".cache" / "semantic_cache.sqlite",
        ]
    )
    seen: set[str] = set()
    for path in candidates:
        key = str(path.resolve()) if path.exists() else str(path)
        if key in seen:
            continue
        seen.add(key)
        try:
            if path.is_file():
                path.unlink(missing_ok=True)
            for suffix in ("-wal", "-shm"):
                side = Path(str(path) + suffix)
                if side.is_file():
                    side.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass
    reset_connection_state()


def store(question: str, response: dict) -> None:
    if not _enabled() or not (question or "").strip():
        return
    from jev_s3_cache_version import current_s3_cache_version, stamp_cache_entry

    ver = current_s3_cache_version()
    key = cache_key(question, ver)
    payload = stamp_cache_entry(dict(response))
    payload.pop("semantic_cache_hit", None)
    blob = json.dumps(payload, ensure_ascii=False, default=str)
    norm = _normalize_cache_question(question)
    now = time.time()
    try:
        with _WRITE_LOCK:
            with _db_session() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    conn.execute(
                        """
                        INSERT INTO semantic_cache (
                            cache_key, question_norm, schema_version, payload, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(cache_key) DO UPDATE SET
                            payload = excluded.payload,
                            updated_at = excluded.updated_at,
                            schema_version = excluded.schema_version
                        """,
                        (key, norm, ver, blob, now),
                    )
                    conn.commit()
                except Exception:  # noqa: BLE001
                    try:
                        conn.rollback()
                    except Exception:  # noqa: BLE001
                        pass
                    raise
    except Exception:  # noqa: BLE001
        pass


def clear_all() -> None:
    if not _enabled():
        return
    try:
        with _WRITE_LOCK:
            with _db_session() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    conn.execute("DELETE FROM semantic_cache")
                    conn.commit()
                except Exception:  # noqa: BLE001
                    try:
                        conn.rollback()
                    except Exception:  # noqa: BLE001
                        pass
                    raise
    except Exception:  # noqa: BLE001
        pass
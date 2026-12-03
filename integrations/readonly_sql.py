"""Read-only SQL guards (copied into aurix/ — no import of v1 sql_safety)."""
from __future__ import annotations

import re

_WRITE_DDL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|MERGE|EXEC|EXECUTE|"
    r"GRANT|REVOKE|REPLACE|UPSERT|CALL|BACKUP|RESTORE|BULK|OPENROWSET|OPENDATASOURCE|"
    r"RECONFIGURE|DENY|KILL|SHUTDOWN|DBCC)\b",
    re.IGNORECASE,
)
_XP_PATTERN = re.compile(
    r"\b(xp_|sp_[A-Za-z0-9_]+|sp_msforeachtable|sp_executesql)\b",
    re.IGNORECASE,
)
_DBO_SCHEMA_TABLE = re.compile(
    r"\bdbo\.([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\b",
    re.IGNORECASE,
)
_DBO_ENCODED_BRACKET = re.compile(
    r"\[dbo\]\s*\.\s*\[([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\]",
    re.IGNORECASE,
)


def normalize_agent_sql_identifiers(query: str) -> str:
    out = _DBO_ENCODED_BRACKET.sub(r"[\1].[\2]", query or "")
    return _DBO_SCHEMA_TABLE.sub(r"[\1].[\2]", out)


def _mask_sql_string_literals(sql: str) -> str:
    out = re.sub(r"N?'(?:''|[^'])*'", "''", sql, flags=re.IGNORECASE)
    out = re.sub(r'"(?:""|[^"])*"', '""', out)
    return out


def assert_readonly_sql(query: str) -> None:
    if not query or not str(query).strip():
        raise ValueError("Empty SQL is not allowed.")
    normalized = re.sub(r"/\*.*?\*/", "", query, flags=re.DOTALL)
    normalized = re.sub(r"--[^\n]*", "", normalized).strip().rstrip(";")
    if not re.match(r"^(WITH\b|SELECT\b)", normalized, re.IGNORECASE):
        raise ValueError("Only SELECT (or WITH … SELECT) read-only queries are permitted.")
    if _WRITE_DDL.search(normalized):
        raise ValueError("Write/DDL/admin SQL is blocked — database access is read-only.")
    if _XP_PATTERN.search(normalized):
        raise ValueError("Extended stored procedures are blocked — database access is read-only.")
    if re.search(r"\bSELECT\b[\s\S]*\bINTO\b", normalized, re.IGNORECASE):
        raise ValueError("SELECT INTO is blocked — database access is read-only.")
    masked = _mask_sql_string_literals(normalized)
    if ";" in masked:
        parts = [p.strip() for p in masked.split(";") if p.strip()]
        if len(parts) > 1:
            raise ValueError("Multiple SQL statements are not allowed.")


_PERMANENT = ("40515", "(207)", "207)", "(208)", "208)", "(102)", "102)", "(229)", "229)")
_TRANSIENT = ("1205", "deadlock", "connection reset", "timeout", "08s01", "40197", "40613")


def classify_sql_exception(exc: BaseException | str) -> str:
    text = str(exc).lower()
    for m in _PERMANENT:
        if m.lower() in text:
            return "permanent"
    for m in _TRANSIENT:
        if m.lower() in text:
            return "transient"
    return "unknown"


def max_retries_for_exception(exc: BaseException | str) -> int:
    return 0 if classify_sql_exception(exc) == "permanent" else 1

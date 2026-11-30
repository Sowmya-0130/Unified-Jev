"""Enforce read-only SQL for LLM-generated queries (SELECT / WITH only)."""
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
# Encoded shadow form: [dbo].[schema.table] → [schema].[table]
_DBO_ENCODED_BRACKET = re.compile(
    r"\[dbo\]\s*\.\s*\[([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\]",
    re.IGNORECASE,
)


def normalize_agent_sql_identifiers(query: str) -> str:
    """
    AutoGen often emits dbo.Schema.Table / [dbo].[Schema.Table] from metadata labels.
    On Azure SQL the real object is usually [Schema].[Table].
    """
    out = _DBO_ENCODED_BRACKET.sub(r"[\1].[\2]", query or "")
    return _DBO_SCHEMA_TABLE.sub(r"[\1].[\2]", out)


def _mask_sql_string_literals(sql: str) -> str:
    """Replace N'…' / '…' / "…" literals so ; inside strings is not a statement split."""
    out = re.sub(r"N?'(?:''|[^'])*'", "''", sql, flags=re.IGNORECASE)
    out = re.sub(r'"(?:""|[^"])*"', '""', out)
    return out


def assert_readonly_sql(query: str) -> None:
    """Raise ValueError if the statement is not a safe read-only SELECT."""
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
    # SELECT … INTO creates a table — treat as write.
    if re.search(r"\bSELECT\b[\s\S]*\bINTO\b", normalized, re.IGNORECASE):
        raise ValueError("SELECT INTO is blocked — database access is read-only.")
    masked = _mask_sql_string_literals(normalized)
    if ";" in masked:
        parts = [p.strip() for p in masked.split(";") if p.strip()]
        if len(parts) > 1:
            raise ValueError("Multiple SQL statements are not allowed.")
"""Classify Sql_tool payloads for S7 vs validation repair (deterministic)."""
from __future__ import annotations

import json
import re
from typing import Any

_SCHEMA_MISMATCH_ODBC = re.compile(r"\b(42S22|42S02)\b", re.IGNORECASE)
_INVALID_COLUMN = re.compile(
    r"Invalid column name\s+'([^']+)'",
    re.IGNORECASE,
)
_INVALID_OBJECT = re.compile(
    r"Invalid object name\s+'([^']+)'",
    re.IGNORECASE,
)


def _try_parse_json(raw: str) -> Any | None:
    text = str(raw or "").strip()
    if not text.startswith("{") and not text.startswith("["):
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def schema_mismatch_reason(body: str) -> str | None:
    """Detail for logs when ODBC reports unknown column/table (42S22 / 42S02)."""
    raw = str(body or "")
    if not raw:
        return None
    col = _INVALID_COLUMN.search(raw)
    if col:
        return f"Invalid column name '{col.group(1)}'"
    obj = _INVALID_OBJECT.search(raw)
    if obj:
        return f"Invalid object name '{obj.group(1)}'"
    if _SCHEMA_MISMATCH_ODBC.search(raw):
        if "invalid column" in raw.lower():
            return "Invalid column name (42S22)"
        if "invalid object" in raw.lower():
            return "Invalid object name (42S02)"
        return "Database schema mismatch"
    return None


def is_db_schema_mismatch_body(body: str) -> bool:
    return schema_mismatch_reason(body) is not None


# SQL Server: AVG/SUM on nvarchar (8117) or CAST nvarchar→float dirty values (8114).
_NUMERIC_CAST_ODBC = re.compile(
    r"(?is)(?:\b8117\b|\b8114\b|"
    r"Operand data type\s+\w+\s+is invalid for\s+(?:avg|sum|min|max)\s+operator|"
    r"Error converting data type\s+\w+\s+to\s+(?:float|int|decimal|numeric|real))"
)


def is_numeric_cast_error_body(body: str) -> bool:
    """True when execute failed because aggregate/CAST cannot coerce stringish values."""
    return bool(_NUMERIC_CAST_ODBC.search(str(body or "")))


def is_validation_error_body(body: str) -> bool:
    raw = str(body or "")
    if "sql_pipeline_error" in raw:
        return True
    data = _try_parse_json(raw)
    return isinstance(data, dict) and bool(data.get("sql_pipeline_error"))


def is_safety_blocked_body(body: str) -> bool:
    data = _try_parse_json(str(body or ""))
    if isinstance(data, dict) and str(data.get("status") or "") == "safety_gate":
        return True
    return "safety_gate" in str(body or "") and "pre-chat safety" in str(body or "").lower()


def validation_error_class(body: str) -> str | None:
    data = _try_parse_json(str(body or ""))
    if isinstance(data, dict) and data.get("sql_pipeline_error"):
        return str(data.get("class") or "").strip() or None
    return None


def is_ambiguous_column_error(body: str) -> bool:
    return validation_error_class(body) == "ambiguous_column"


def validation_repair_reason(body: str) -> str:
    data = _try_parse_json(str(body or ""))
    if isinstance(data, dict) and data.get("sql_pipeline_error"):
        cls = data.get("class") or "validation"
        msg = data.get("message") or "SQL did not pass validation"
        return f"SQL validation failed ({cls}): {msg}"
    if is_safety_blocked_body(body):
        return "SQL execution was blocked by safety gate before database run."
    return "SQL validation failed."


def s7_indicates_validation(rcheck: dict) -> bool:
    if not isinstance(rcheck, dict):
        return False
    if rcheck.get("pipeline_validation"):
        return True
    return str(rcheck.get("error_type") or "") in ("validation", "safety_gate")


def pipeline_failure_detail(*, question: str, last_sql_out: str) -> str:
    """Operator detail for terminal / logs (not shown in Streamlit)."""
    from trace_log_safe import redact_for_trace

    raw = redact_for_trace(str(last_sql_out or "").strip())
    q = redact_for_trace((question or "").strip())
    if is_validation_error_body(raw):
        return f"{validation_repair_reason(raw)} | question={q[:240]!r}"
    if is_safety_blocked_body(raw):
        return f"safety_gate_sql_blocked | question={q[:240]!r} | body={raw[:400]}"
    return f"pipeline_sql_exit | question={q[:240]!r} | last_sql_out={raw[:800]}"


def log_pipeline_failure(
    *,
    question: str,
    last_sql_out: str,
    termination: str = "pipeline_sql_exit",
) -> None:
    try:
        from jev_trace import trace_stdout

        detail = pipeline_failure_detail(question=question, last_sql_out=last_sql_out)
        trace_stdout(f"{termination}: {detail}")
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).warning(
            "%s: %s", termination, pipeline_failure_detail(question=question, last_sql_out=last_sql_out)
        )


def user_message_for_failed_pipeline(*, question: str, last_sql_out: str) -> str:
    """Short user-facing text when pipeline exits without Insight (no catalog/trace jargon)."""
    raw = str(last_sql_out or "").strip()
    if is_safety_blocked_body(raw):
        return (
            "This question could not be answered because the safety check did not allow it. "
            "Try rephrasing your question."
        )
    if is_validation_error_body(raw):
        return (
            "No database result is available for this question yet. "
            "Try adding a specific fund name, table, or time range."
        )
    lower = raw.lower()
    if "invalid object" in lower or "does not exist" in lower:
        return (
            "The query referenced data that is not available under that name. "
            "Try being more specific about which fund or dataset you mean."
        )
    if "sql catalog not warm" in lower:
        return "The data catalog is still loading. Wait a moment, refresh, and try again."
    if raw == "[]" or raw.startswith("[]"):
        return "The query ran successfully but found no matching rows for this question."
    if "an error occurred" in lower[:220] or lower.startswith("error"):
        return (
            "The database could not run the generated query for this question. "
            "Try rephrasing or narrowing the question."
        )
    return (
        "No database answer is available for this question right now. "
        "Try rephrasing or adding more detail."
    )
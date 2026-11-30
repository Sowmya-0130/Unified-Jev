"""Constructive SQL validation feedback for Sql_Generator repair (no boolean-only failures)."""
from __future__ import annotations

from typing import Any

from sql_tool_outcome import is_db_schema_mismatch_body, is_validation_error_body, schema_mismatch_reason


def _count_alias_instruction() -> str:
    return (
        "For counts, use COUNT(*) AS total_count (do NOT abbreviate as cnt, n, or qty). "
        "Use only column names from the linked schema DDL."
    )


def build_schema_mismatch_critique(body: str) -> dict[str, Any]:
    err = schema_mismatch_reason(body) or "Database schema mismatch"
    return {
        "is_valid": False,
        "error": err,
        "instruction": _count_alias_instruction(),
    }


def build_validation_critique(body: str) -> dict[str, Any]:
    """Critique for sql_pipeline validation errors or ODBC schema failures."""
    raw = str(body or "")
    if is_db_schema_mismatch_body(raw):
        return build_schema_mismatch_critique(raw)
    if is_validation_error_body(raw):
        import json

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {}
        if isinstance(data, dict) and data.get("sql_pipeline_error"):
            cls = str(data.get("class") or "validation")
            msg = str(data.get("message") or "SQL did not pass validation")
            return {
                "is_valid": False,
                "error": f"{cls}: {msg}",
                "instruction": _count_alias_instruction(),
            }
    return {
        "is_valid": False,
        "error": "SQL validation failed",
        "instruction": _count_alias_instruction(),
    }


def format_critique_repair_prompt(critique: dict[str, Any]) -> str:
    err = str(critique.get("error") or "Unknown error")
    instruction = str(critique.get("instruction") or _count_alias_instruction())
    return (
        "Your previous SQL failed.\n"
        f"Reason: {err}\n"
        f"Fix it by following this instruction: {instruction}"
    )
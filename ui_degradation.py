"""User-facing warnings for silent pipeline degradations (no stack traces in UI)."""
from __future__ import annotations

from typing import Any


def termination_reason(output: dict[str, Any] | None) -> str:
    if not output:
        return ""
    jt = output.get("jev_trace") or {}
    term = jt.get("termination")
    if isinstance(term, dict):
        return str(term.get("reason") or "").strip()
    if term:
        return str(term).strip()
    return str(jt.get("termination_reason") or output.get("Reasoning") or "").strip()


def degradation_warning(output: dict[str, Any] | None) -> str | None:
    """Short Streamlit warning text, or None if no degraded path."""
    reason = termination_reason(output)
    if not reason:
        return None

    docs = bool(str(output.get("llm_answer") or "").strip())
    sql = bool(str(output.get("query_answer") or "").strip())

    if reason in ("pipeline_sql_honest_template", "request_timeout"):
        if docs and not sql:
            return (
                "The database query took too long, so this answer is based on "
                "documents only."
            )
        if reason == "pipeline_sql_honest_template":
            return (
                "I couldn't complete the database query in time. "
                "Here is the best context I could provide."
            )
        return (
            "The request timed out before the database finished. "
            "Try again or narrow the question."
        )

    if reason == "pipeline_sql_no_rows":
        return (
            "I couldn't find exact rows for those filters in the database. "
            "The answer below reflects no matching data."
        )

    if reason == "pipeline_sql_entity_not_found":
        return None

    if reason == "pipeline_semantic_not_found" and sql and not docs:
        return (
            "I couldn't find matching documents; this answer uses database results only."
        )

    if reason == "both_independent" and sql and docs:
        return None

    if reason.startswith("pipeline_sql") and reason not in (
        "pipeline_sql_completed",
        "pipeline_sql_template",
        "pipeline_sql_no_rows",
        "pipeline_sql_entity_not_found",
    ):
        return (
            "Something blocked the full SQL path. "
            "Check the terminal trace if you need operator detail."
        )

    return None
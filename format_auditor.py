"""
Format Auditor — dynamic check that the answer shows what the question asked for.

No domain hardcoding: compares user_question ↔ result column keys ↔ answer text.
Rejects missing asked fields and leaked unasked columns; orchestrator re-templates.
"""
from __future__ import annotations

import json
import re
from typing import Any


def audit_answer_format(
    *,
    question: str,
    answer: str,
    result_payload: str,
    use_llm: bool = False,
) -> dict[str, Any]:
    """
    JEV-style format gate after Insight/template.

    Returns is_valid, requested_columns, missing_fields, extra_fields, reason.
    """
    from answer_template import (
        _parse_rows,
        missing_requested_column_values,
        select_output_columns,
    )

    rows = _parse_rows(result_payload) or []
    columns = list(rows[0].keys()) if rows else []
    requested = select_output_columns(question, columns) if columns else []
    missing = missing_requested_column_values(question, answer, rows)
    extras = extra_unasked_column_values(question, answer, rows)

    ok = not missing and not extras
    detail = {
        "is_valid": ok,
        "requested_columns": requested,
        "missing_fields": missing,
        "extra_fields": extras,
        "columns": columns,
        "row_count": len(rows),
        "source": "format_auditor_deterministic",
    }
    if ok:
        detail["reason"] = (
            f"Answer format matches question — fields {requested or columns}."
        )
        return detail

    q = (question or "").strip()
    detail["reason"] = (
        f"User asked: {q}. Result columns: {columns}. "
        f"Requested: {requested}. Missing: {missing or '—'}. "
        f"Extra (not asked): {extras or '—'}. "
        "Re-format with only the asked fields."
    )
    detail["fix_instruction"] = (
        "Re-run format_dynamic_answer using only requested_columns; "
        "do not print unasked columns."
    )

    if use_llm and not ok:
        llm = _llm_format_audit(question, answer, columns, requested)
        if llm is not None:
            detail.update(llm)
            detail["source"] = "format_auditor_llm"
    return detail


def extra_unasked_column_values(
    question: str,
    answer: str,
    rows: list[dict[str, Any]],
) -> list[str]:
    """
    Columns present in the SQL result that the question did NOT ask for,
    but whose values (or labels) leaked into the answer.
    """
    from answer_template import select_output_columns, _human_label_column, _format_number_locale

    if not rows:
        return []
    cols = list(rows[0].keys())
    requested = set(select_output_columns(question, cols))
    # If formatter fell back to all columns, nothing is "extra".
    if set(requested) == set(cols):
        return []
    qa = (answer or "").lower()
    if not qa:
        return []
    extras: list[str] = []
    sample = rows[:5]
    for col in cols:
        # Cycle 77: ignore empty/junk column keys from bad aliases.
        if not str(col or "").strip():
            continue
        if col in requested:
            continue
        label = _human_label_column(col).lower()
        # Label leak: "Order Id:" printed when not requested.
        if label and len(label) >= 3 and label in qa:
            extras.append(col)
            continue
        for row in sample:
            v = row.get(col)
            if v is None:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                needles = {
                    _format_number_locale(v).lower(),
                    str(v),
                    str(int(v)) if float(v) == int(v) else "",
                }
            else:
                s = str(v).strip()
                needles = {s.lower()} if len(s) >= 3 else set()
            if any(n and n in qa for n in needles if n):
                extras.append(col)
                break
    return extras


def _llm_format_audit(
    question: str,
    answer: str,
    columns: list[str],
    requested: list[str],
) -> dict[str, Any] | None:
    """Optional LLM second opinion — still grounded on result keys only."""
    try:
        from API_unified import SQL_INTENT_JUDGE_USE_LLM

        if not SQL_INTENT_JUDGE_USE_LLM:
            return None
    except Exception:  # noqa: BLE001
        return None
    prompt = (
        "You are Format_Auditor. Decide if the answer shows exactly what the user asked.\n"
        "Use ONLY the question and the listed result columns — no invented domain rules.\n"
        f"user_question: {question}\n"
        f"result_columns: {columns}\n"
        f"heuristic_requested: {requested}\n"
        f"answer:\n{(answer or '')[:3000]}\n"
        'Return ONLY JSON: {"is_valid": bool, "missing_fields": [column,...], '
        '"extra_fields": [column,...], "reason": "..."}\n'
    )
    try:
        from network_wall import run_wall_bounded
        from agent_runner import agent_llm_turn
        import aurix_core as core

        raw = run_wall_bounded(
            lambda: agent_llm_turn(
                getattr(core, "Insight_Generator", None) or core.Sql_Generator,
                prompt,
                sender=core.user_proxy,
            ),
            timeout_s=2.5,
        )
    except Exception:  # noqa: BLE001
        return None
    return _parse_format_json(str(raw or ""))


def _parse_format_json(raw: str) -> dict[str, Any] | None:
    text = (raw or "").strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.I)
    text = re.sub(r"```\s*$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[^{}]*\"is_valid\"[^{}]*\}", text, flags=re.DOTALL)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict) or "is_valid" not in data:
        return None
    return {
        "is_valid": bool(data.get("is_valid")),
        "missing_fields": list(data.get("missing_fields") or []),
        "extra_fields": list(data.get("extra_fields") or []),
        "reason": str(data.get("reason") or "").strip(),
    }

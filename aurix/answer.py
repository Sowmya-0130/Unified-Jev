"""Deterministic scalar answers + Insight_Generator for larger tables + grounding."""
from __future__ import annotations

import json
import re
from typing import Any

from aurix.knowledge import strip_guess
from aurix.llm import chat_json
from aurix.status import Status
from aurix.trace import get_trace

_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_])(-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+\.\d+|-?\d+)(?![A-Za-z0-9_])"
)


def _nums_in(text: str) -> list[float]:
    out = []
    for m in _NUM_RE.finditer(text or ""):
        try:
            out.append(float(m.group(1).replace(",", "")))
        except ValueError:
            continue
    return out


def _result_numbers(rows: list[dict[str, Any]]) -> set[float]:
    found: set[float] = set()
    for row in rows:
        for v in row.values():
            if v is None:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                found.add(float(v))
            else:
                try:
                    found.add(float(str(v).replace(",", "")))
                except ValueError:
                    pass
    return found


def grounding_ok(answer: str, rows: list[dict[str, Any]], *, tol: float = 0.01) -> bool:
    """Every number in the answer must exist in the result (within tol)."""
    allowed = _result_numbers(rows)
    if not allowed and not _nums_in(answer):
        return True
    for n in _nums_in(answer):
        if not any(abs(n - a) <= tol for a in allowed):
            return False
    return True


def format_deterministic(rows: list[dict[str, Any]], plan: dict[str, Any] | None) -> str:
    label = strip_guess(str((plan or {}).get("answer_label") or "result"))
    if not rows:
        return ""
    if len(rows) == 1 and len(rows[0]) == 1:
        val = next(iter(rows[0].values()))
        if val is None:
            return f"No value for {label}."
        if isinstance(val, float):
            return f"{label}: {val:.2f}" if abs(val) >= 0.01 or val == 0 else f"{label}: {val}"
        return f"{label}: {val}"
    # ≤3 rows: compact sentence
    parts = []
    for row in rows[:3]:
        parts.append(", ".join(f"{k}={v}" for k, v in row.items()))
    return f"{label}: " + "; ".join(parts)


def build_answer(
    rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    question: str,
    *,
    allow_insight: bool = True,
    llm_timeout_s: float = 45.0,
) -> tuple[Status, str]:
    tr = get_trace()
    if not rows:
        filt = ", ".join((plan or {}).get("filters") or []) or "the requested filters"
        tr.mark("no_rows")
        return Status.NO_ROWS, f"no matching records for {filt}"

    if len(rows) <= 3:
        text = format_deterministic(rows, plan)
        if not grounding_ok(text, rows):
            # fall back to raw values only
            text = format_deterministic(rows, {"answer_label": "result"})
        tr.mark("answer_deterministic", rows=len(rows))
        return Status.OK, text

    if not allow_insight:
        text = format_deterministic(rows[:3], plan) + f" (showing 3 of {len(rows)})"
        return Status.OK, text

    payload = {
        "question": question,
        "plan": plan or {},
        "rows": rows[:50],
        "row_count": len(rows),
        "instruction": "Write a short analyst answer. Every number must appear in rows. JSON {\"answer\": \"...\"}.",
    }
    data = chat_json(
        "You are Insight_Generator. JSON only. No invented numbers.",
        json.dumps(payload, ensure_ascii=False, default=str),
        agent="Insight_Generator",
        timeout_s=llm_timeout_s,
    )
    text = strip_guess(str(data.get("answer") or data.get("raw") or ""))
    if not text or not grounding_ok(text, rows):
        text = format_deterministic(rows[:3], plan) + f" (showing 3 of {len(rows)}; insight ungrounded)"
        tr.mark("insight_ungrounded_fallback")
    else:
        tr.mark("answer_insight", rows=len(rows))
    return Status.OK, text

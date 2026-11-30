"""Deterministic scalar/list answers; units only when known from catalog."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from aurix.knowledge import strip_guess
from aurix.status import Status
from aurix.trace import get_trace

_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_])(-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+\.\d+|-?\d+)(?![A-Za-z0-9_])"
)
_FAKE_UNIT_RE = re.compile(
    r"\b(USD|INR|EUR|GBP|currency unknown|unknown currency)\b", re.I
)
_HELPER_COLS = re.compile(
    r"(?i)^(line_count|row_count|n_lines|cnt|rn|rank|lines)$"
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
        for k, v in row.items():
            if _HELPER_COLS.match(str(k) or ""):
                continue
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
    allowed = _result_numbers(rows)
    if not allowed and not _nums_in(answer):
        return True
    for n in _nums_in(answer):
        if not any(abs(n - a) <= tol for a in allowed):
            return False
    return True


def format_number(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, datetime):
        if v.hour == 0 and v.minute == 0 and v.second == 0:
            return v.strftime("%Y-%m-%d")
        return v.isoformat(sep=" ", timespec="seconds")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, str):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})[ T]00:00:00", v)
        if m:
            return m.group(1)
        if re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            return v
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(f - round(f)) < 1e-9:
        return f"{int(round(f)):,}"
    return f"{f:,.2f}"


def _humanize(alias: str) -> str:
    s = re.sub(r"[_\.]+", " ", (alias or "").strip())
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return "Result"
    return s[:1].upper() + s[1:]


def _clean_label(label: str, *, allow_unit: bool) -> str:
    label = strip_guess(label or "")
    if not allow_unit:
        label = _FAKE_UNIT_RE.sub("", label)
        label = re.sub(r"\(\s*\)", "", label)
        label = " ".join(label.split()).strip(" :-")
    return label


def _drop_helpers(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if not _HELPER_COLS.match(str(k) or "")}


def format_scalar(
    rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    *,
    known_unit: str | None = None,
) -> str:
    """Format as 'Label: value.' — no is/are grammar guessing."""
    plan = plan or {}
    label = _clean_label(str(plan.get("answer_label") or ""), allow_unit=bool(known_unit))
    if not rows:
        return ""
    row = _drop_helpers(rows[0])
    if not label and row:
        label = _humanize(str(next(iter(row.keys()))))
    if not label:
        label = "Result"
    if known_unit and known_unit.lower() not in label.lower():
        # Unit only when catalog provides it; append once
        pass
    if len(row) == 1:
        key, val = next(iter(row.items()))
        if val is None:
            return f"No value for {label}."
        num = format_number(val)
        if known_unit:
            return f"{label}: {num} {known_unit}."
        return f"{label}: {num}."
    parts = [f"{k.replace('_', ' ')}={format_number(v)}" for k, v in row.items()]
    return f"{label}: {'; '.join(parts)}."


def format_markdown_table(rows: list[dict[str, Any]], *, max_rows: int = 50) -> str:
    if not rows:
        return ""
    cleaned = [_drop_helpers(r) for r in rows[:max_rows]]
    headers = list(cleaned[0].keys())
    if not headers:
        return ""

    def hdr(h: str) -> str:
        return str(h).replace("_", " ").strip()

    lines = [
        "| " + " | ".join(hdr(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in cleaned:
        lines.append("| " + " | ".join(format_number(row.get(h)) for h in headers) + " |")
    if len(rows) > max_rows:
        lines.append(f"\n_(showing {max_rows} of {len(rows)})_")
    return "\n".join(lines)


def format_deterministic(
    rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    *,
    allow_unit: bool = False,
    max_rows: int | None = None,
    known_unit: str | None = None,
) -> str:
    if not rows:
        return ""
    if len(rows) == 1:
        return format_scalar(rows, plan, known_unit=known_unit if allow_unit else None)
    return format_markdown_table(rows, max_rows=max_rows or len(rows))


def user_safe_error(kind: str = "error") -> str:
    if kind == "timeout":
        return "The request timed out. Please try again."
    if kind == "refused":
        return "I could not safely answer that question."
    if kind == "oos":
        return "That question is out of scope for the available datasets."
    return "I could not complete that request."


def build_answer(
    rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    question: str,
    *,
    allow_insight: bool = True,
    llm_timeout_s: float = 45.0,
    known_unit: str | None = None,
    ranked_top_n: int = 5,
    list_cap: int = 50,
) -> tuple[Status, str]:
    tr = get_trace()
    tr.stage_begin("answer")
    allow_unit = bool(known_unit)
    try:
        if not rows:
            tr.mark("no_rows")
            return Status.NO_ROWS, "No matching rows."
        if not any(
            value is not None
            for row in rows
            for key, value in row.items()
            if not _HELPER_COLS.match(str(key) or "")
        ):
            tr.mark("no_rows_null_aggregate")
            return Status.NO_ROWS, "No matching rows."

        text = format_deterministic(
            rows,
            plan,
            allow_unit=allow_unit,
            max_rows=list_cap,
            known_unit=known_unit,
        )
        if not grounding_ok(text, rows):
            text = format_deterministic(
                rows, {"answer_label": "Result"}, allow_unit=False, max_rows=list_cap
            )
        tr.mark("answer_deterministic", rows=len(rows))
        return Status.OK, text
    finally:
        tr.stage_end("answer")

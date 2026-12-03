"""Deterministic scalar/list answers; units only when known from catalog."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from numbers import Number
from typing import Any

from integrations.knowledge import strip_guess
from core.status import Status
from core.trace import get_trace

_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_])(-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+\.\d+|-?\d+)(?![A-Za-z0-9_])"
)
_FAKE_UNIT_RE = re.compile(
    r"\b(USD|INR|EUR|GBP|currency unknown|unknown currency)\b", re.I
)
_HELPER_COLS = re.compile(
    r"(?i)^(line_count|row_count|n_lines|cnt|rn|rank|lines)$"
)
_GRAND_TOTAL_COL = re.compile(r"(?i)^grand[_\s]*total(?:[_\s]|$)")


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
                    if isinstance(v, str):
                        found.update(_nums_in(v))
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


def _currency_unit(
    plan: dict[str, Any] | None, known_unit: str | None
) -> str | None:
    if not known_unit:
        return None
    plan = plan or {}
    aggregate = " ".join(
        str(plan.get(key) or "") for key in ("aggregate", "operation")
    ).upper()
    measure_label = " ".join(
        str(plan.get(key) or "") for key in ("measure", "answer_label")
    ).lower().replace("_", " ")
    if not re.search(r"\b(SUM|AVG|AVERAGE|MIN|MAX)\b", aggregate):
        return None
    if re.search(r"\b(ratio|percent|percentage)\b", measure_label):
        return None
    unit = known_unit.strip().upper()
    return unit if re.fullmatch(r"[A-Z]{3}", unit) else None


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
    known_unit = _currency_unit(plan, known_unit)
    label = _clean_label(str(plan.get("answer_label") or ""), allow_unit=bool(known_unit))
    if not rows:
        return ""
    row = _drop_helpers(rows[0])
    if not label:
        label = "Result"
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


_ID_COL = re.compile(r"(?i:(^|[_\s])(id|code|key|no|number)$)|[a-z]I[Dd]$")


_GENERIC_LABEL = re.compile(r"(?i)^(n|cnt|count|value|result|total|num|x)$")
_Q_LEAD = re.compile(r"(?i)^\s*(how\s+many|how\s+much|what\s+(is|was|are|were)\s+the|what\s+(is|was)|number\s+of)\s+")
_Q_FILLER = re.compile(r"(?i)\b(are|is|were|was|there|do|does|did|have|has)\b")


def _label_from_question(question: str) -> str:
    """'How many products are in the retail catalog?' -> 'Products in the retail catalog'."""
    q = _Q_LEAD.sub("", (question or "").strip().rstrip("?.! "))
    q = " ".join(_Q_FILLER.sub(" ", q).split())
    return (q[:1].upper() + q[1:]) if q else ""


def format_direct(
    rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    *,
    known_unit: str | None = None,
    question: str = "",
) -> str:
    """One-row results as a direct, readable answer: 'Orders count: **100**.' /
    'Order total for Order ID O1000: **5,663.50**.' Values are copied from the row, never derived."""
    plan = plan or {}
    if not rows:
        return ""
    unit = _currency_unit(plan, known_unit)
    row = _drop_helpers(rows[0])
    label = _clean_label(str(plan.get("answer_label") or ""), allow_unit=bool(unit))
    if len(row) == 1:
        key, val = next(iter(row.items()))
        label = _humanize(label if label and "_" not in label else str(key))
        if _GENERIC_LABEL.match(label.strip()):  # alias 'n' says nothing; the question does
            label = _label_from_question(question) or label
        if val is None:
            return f"No value for {label}."
        return f"{label}: **{format_number(val)}**{' ' + unit if unit else ''}."
    nums = [k for k, v in row.items() if _is_numeric_value(v) and not _ID_COL.search(str(k))]
    if len(nums) == 1 and all(v is not None for v in row.values()):
        measure = nums[0]
        keys = ", ".join(f"{_humanize(str(k))} {format_number(v)}" for k, v in row.items() if k != measure)
        return f"{_humanize(str(measure))} for {keys}: **{format_number(row[measure])}**{' ' + unit if unit else ''}."
    return "; ".join(f"{_humanize(str(k))}: **{format_number(v)}**" for k, v in row.items()) + "."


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


def _is_numeric_value(value: Any) -> bool:
    return isinstance(value, (Number, Decimal)) and not isinstance(value, bool)


def _is_grand_total_column(key: Any) -> bool:
    return bool(_GRAND_TOTAL_COL.match(str(key).strip()))


def _rollup_total_row(
    rows: list[dict[str, Any]], plan: dict[str, Any] | None
) -> tuple[int, str, Any] | None:
    candidates: list[tuple[int, str, Any]] = []
    for index, row in enumerate(rows):
        label_columns = [
            key
            for key, value in row.items()
            if not _HELPER_COLS.match(str(key) or "")
            and not _is_grand_total_column(key)
            and not _is_numeric_value(value)
        ]
        if not label_columns or any(row.get(key) is not None for key in label_columns):
            continue
        if not any(
            other.get(key) is not None
            for other_index, other in enumerate(rows)
            if other_index != index
            for key in label_columns
        ):
            continue

        measures = [
            (key, value)
            for key, value in row.items()
            if _is_numeric_value(value)
            and not _HELPER_COLS.match(str(key) or "")
            and not _is_grand_total_column(key)
        ]
        if len(measures) == 1:
            key, value = measures[0]
            candidates.append((index, key, value))
            continue
        if not measures:
            continue

        hints = " ".join(
            str(plan.get(key) or "")
            for key in ("answer_label", "measure")
        ).lower()
        scored = [
            (
                len(set(re.findall(r"[a-z0-9]+", key.lower())) & set(
                    re.findall(r"[a-z0-9]+", hints)
                )),
                key,
                value,
            )
            for key, value in measures
        ]
        best_score = max(score for score, _, _ in scored)
        best = [(key, value) for score, key, value in scored if score == best_score]
        if best_score and len(best) == 1:
            key, value = best[0]
            candidates.append((index, key, value))

    return candidates[0] if len(candidates) == 1 else None


def _breakdown_total_label(plan: dict[str, Any] | None, measure_key: str) -> str:
    plan = plan or {}
    label = _clean_label(str(plan.get("answer_label") or ""), allow_unit=False)
    label = re.sub(r"[_\.]+", " ", label)
    label = re.sub(r"(?i)^(?:grand\s+)?total(?:\s+of)?\s*", "", label).strip(" :-")
    if not label:
        measure = str(plan.get("measure") or measure_key).rsplit(".", 1)[-1]
        label = _humanize(measure)
        label = re.sub(r"(?i)^(?:sum|total)\s*", "", label).strip(" :-")
    return label[:1].lower() + label[1:] if label else "value"


def _format_breakdown_total(
    rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    measure_key: str,
    total: Any,
    *,
    max_rows: int | None,
) -> str:
    table = format_markdown_table(rows, max_rows=max_rows or len(rows)) if rows else ""
    summary = f"**Total {_breakdown_total_label(plan, measure_key)}: {format_number(total)}**"
    return f"{table}\n\n{summary}" if table else summary


def format_deterministic(
    rows: list[dict[str, Any]],
    plan: dict[str, Any] | None,
    *,
    allow_unit: bool = False,
    max_rows: int | None = None,
    known_unit: str | None = None,
    sql: str | None = None,
) -> str:
    if not rows:
        return ""
    plan = plan or {}
    known_unit = _currency_unit(plan, known_unit)
    allow_unit = bool(allow_unit and known_unit)
    grand_total_key = next(
        (key for row in rows for key in row if _is_grand_total_column(key)),
        None,
    )
    if grand_total_key is not None:
        total = next(
            (row[grand_total_key] for row in rows if row.get(grand_total_key) is not None),
            None,
        )
        details = [
            {key: value for key, value in row.items() if key != grand_total_key}
            for row in rows
        ]
        if total is not None:
            measure_key = next(
                (
                    key
                    for row in rows
                    for key, value in row.items()
                    if key != grand_total_key
                    and _is_numeric_value(value)
                    and not _HELPER_COLS.match(str(key) or "")
                ),
                str(plan.get("measure") or "value"),
            )
            return _format_breakdown_total(
                details, plan, measure_key, total, max_rows=max_rows
            )

    rollup = _rollup_total_row(rows, plan) if re.search(r"\bROLLUP\s*\(", sql or "", re.I) else None
    if rollup is not None:
        index, measure_key, total = rollup
        details = [row for row_index, row in enumerate(rows) if row_index != index]
        return _format_breakdown_total(
            details, plan, measure_key, total, max_rows=max_rows
        )
    if len(rows) == 1:
        return format_scalar(rows, plan, known_unit=known_unit if allow_unit else None)
    return format_markdown_table(rows, max_rows=max_rows or len(rows))


_HIGH_RE = re.compile(
    r"(?i)\b(most|more|highest|higher|top|largest|biggest|best|maximum|max|greatest|sabse\s+zyada|zyada)\b"
)
_LOW_RE = re.compile(
    r"(?i)\b(least|less|fewer|fewest|lowest|lower|smallest|minimum|min|worst|sabse\s+kam)\b"
)
_WHICH_RE = re.compile(r"(?i)\b(which|who|what|kaun|kis|kya)\b")


def headline_for_ranking(rows: list[dict[str, Any]], question: str) -> str:
    """One-sentence answer for "which/who ... most/least" questions, taken from the rows only.

    Returns "" unless the rows are a ranking (label + numeric measure, already sorted in the
    direction the question asks), so the headline can never contradict the table.
    """
    q = question or ""
    if len(rows) < 2 or not _WHICH_RE.search(q):
        return ""
    want_high = bool(_HIGH_RE.search(q))
    want_low = bool(_LOW_RE.search(q))
    if want_high == want_low:
        return ""
    first = rows[0]
    keys = [k for k in first if not _HELPER_COLS.match(str(k) or "") and not _is_grand_total_column(k)]
    label_key = next((k for k in keys if isinstance(first.get(k), str) and first.get(k)), None)
    measure_key = next(
        (k for k in keys if k != label_key and _is_numeric_value(first.get(k))), None
    )
    if label_key is None or measure_key is None:
        return ""
    values = [r.get(measure_key) for r in rows]
    if not all(_is_numeric_value(v) for v in values):
        return ""
    vals = [float(v) for v in values]
    ordered = all(a >= b for a, b in zip(vals, vals[1:])) if want_high else all(
        a <= b for a, b in zip(vals, vals[1:])
    )
    if not ordered or vals[0] == vals[1]:
        return ""
    measure = _humanize(str(measure_key)).lower()
    word = "highest" if want_high else "lowest"
    second = rows[1]
    return (
        f"**{first[label_key]}** has the {word} {measure}: {format_number(values[0])} "
        f"(next: {second.get(label_key)} with {format_number(values[1])})."
    )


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
    sql: str | None = None,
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
            sql=sql,
        )
        if not grounding_ok(text, rows):
            text = format_deterministic(
                rows,
                {"answer_label": "Result"},
                allow_unit=False,
                max_rows=list_cap,
                sql=sql,
            )
        headline = headline_for_ranking(rows, question)
        if headline and text:
            text = f"{headline}\n\n{text}"
        tr.mark("answer_deterministic", rows=len(rows))
        return Status.OK, text
    finally:
        tr.stage_end("answer")
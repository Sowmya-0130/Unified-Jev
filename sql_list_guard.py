"""Cap unbounded list queries (SQL Server TOP) and truncate insight previews."""
from __future__ import annotations

import json
import re
from typing import Any


_LIST_INTENT = re.compile(
    r"\b(show|list|display|get|fetch|return|give\s+me|all|every|entire|dump)\b",
    re.I,
)
_AGG_INTENT = re.compile(
    r"\b(how\s+many|count|total|sum|average|avg|revenue|amount\s+of)\b",
    re.I,
)
_TOP_RE = re.compile(r"(?i)\bTOP\s*\(\s*\d+\s*\)|\bTOP\s+\d+\b")
_SELECT_RE = re.compile(r"(?i)\bSELECT\b")
_SPECIFIC_FILTER = re.compile(
    r"[\"'][^\"']{2,}[\"']|\b(?:for|of|named|called)\s+[A-Za-z][A-Za-z0-9\s\-]{2,40}",
    re.I,
)


def question_wants_list_or_all(question: str) -> bool:
    q = question or ""
    if not _LIST_INTENT.search(q):
        return False
    if _AGG_INTENT.search(q) and not re.search(r"\b(show|list|display|all|every)\b", q, re.I):
        return False
    return True


def question_has_specific_filter(question: str) -> bool:
    return bool(_SPECIFIC_FILTER.search(question or ""))


def needs_list_row_cap(question: str, sql: str) -> bool:
    if not question_wants_list_or_all(question):
        return False
    if question_has_specific_filter(question):
        return False
    if _TOP_RE.search(sql or ""):
        return False
    if re.search(r"(?i)\b(COUNT|SUM|AVG|MIN|MAX)\s*\(", sql or ""):
        return False
    return True


def inject_sql_server_top(sql: str, top_n: int) -> str:
    """Insert TOP (n) on the outer SELECT when missing."""
    s = (sql or "").strip()
    if not s or top_n < 1:
        return s
    if _TOP_RE.search(s):
        return s
    matches = list(_SELECT_RE.finditer(s))
    if not matches:
        return s
    # WITH … SELECT → cap the final SELECT; plain SELECT → first.
    target = matches[-1] if re.match(r"(?is)^\s*WITH\b", s) else matches[0]
    start = target.start()
    end = target.end()
    after = s[end:]
    dist = re.match(r"(?is)^\s*DISTINCT\b", after)
    if dist:
        after = after[dist.end() :]
        return f"{s[:start]}SELECT DISTINCT TOP ({int(top_n)}){after}"
    return f"{s[:start]}SELECT TOP ({int(top_n)}){after}"


def truncate_sql_result_for_insight(
    payload: str,
    *,
    max_rows: int,
) -> tuple[str, int, int]:
    """
    Return (preview_text, shown_rows, total_rows).
    When truncated, preview includes a leading note for the Insight LLM.
    """
    text = (payload or "").strip()
    max_rows = max(1, int(max_rows))
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text[:4000], 0, 0
    if not isinstance(data, list):
        return text[:4000], 0, 0
    total = len(data)
    if total <= max_rows:
        return json.dumps(data, ensure_ascii=False, default=str)[:8000], total, total
    shown = data[:max_rows]
    note = f"Showing top {max_rows} results out of {total} total."
    body = json.dumps(shown, ensure_ascii=False, default=str)
    return f"{note}\n{body}"[:8000], max_rows, total


def insight_preview_meta(shown: int, total: int) -> dict[str, Any]:
    return {"insight_rows_shown": shown, "insight_rows_total": total}

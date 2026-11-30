"""
Cycle 89: strip SQL-like formula lines from hero answers.

Earlier cycles experimented with ChatGPT-style formula second lines
(AVG/SUM/COUNT…). User feedback: remove them from the UI. Keep parse
helpers for tests/diagnostics; hero path only strips.
"""
from __future__ import annotations

import re
from typing import Any


_AGG_RE = re.compile(
    r"\b(?P<agg>AVG|SUM|COUNT|MIN|MAX)\s*\(\s*(?P<body>.*?)\s*\)",
    re.IGNORECASE | re.DOTALL,
)
_EQ_FILTER = re.compile(
    r"(?:LOWER\s*\(\s*)?\[(?P<col>[^\]]+)\](?:\s*\))?\s*=\s*"
    r"(?:LOWER\s*\(\s*)?N?'(?P<lit>[^']+)'(?:\s*\))?",
    re.IGNORECASE,
)
_IN_FILTER = re.compile(
    r"\[(?P<col>[^\]]+)\]\s+IN\s*\((?P<body>[^)]+)\)",
    re.IGNORECASE,
)
_YEAR_FILTER = re.compile(
    r"YEAR\s*\(\s*\[(?P<col>[^\]]+)\]\s*\)\s*=\s*(?P<yr>\d{4})",
    re.IGNORECASE,
)
_LIT_IN = re.compile(r"N?'([^']+)'", re.IGNORECASE)

_AGG_WORDS = {
    "avg": "average",
    "sum": "sum",
    "count": "count",
    "min": "minimum",
    "max": "maximum",
}


def _col_stem(raw: str) -> str:
    t = (raw or "").strip()
    if not t:
        return ""
    parts = re.findall(r"\[([^\]]+)\]", t)
    if parts:
        return parts[-1].strip()
    if "*" in t:
        return "rows"
    bare = re.sub(r"[\[\]`\"]", "", t)
    if "." in bare:
        bare = bare.split(".")[-1]
    return bare.strip()


def _metric_from_agg_body(body: str) -> str:
    b = (body or "").strip()
    if not b or b == "*":
        return "rows"
    m = re.search(
        r"(?:TRY_)?CAST\s*\(\s*(\[[^\]]+\](?:\s*\.\s*\[[^\]]+\])*)",
        b,
        re.IGNORECASE,
    )
    if m:
        return _col_stem(m.group(1))
    return _col_stem(b)


def parse_aggregate_how(executed_sql: str) -> dict[str, Any] | None:
    """Extract aggregate + metric + simple filters (diagnostics / tests)."""
    sql = (executed_sql or "").strip()
    if not sql:
        return None
    m = _AGG_RE.search(sql)
    if not m:
        return None
    agg = (m.group("agg") or "").upper()
    metric = _metric_from_agg_body(m.group("body") or "")
    if not metric:
        return None
    filters: list[tuple[str, str]] = []
    for fm in _EQ_FILTER.finditer(sql):
        col = _col_stem(fm.group("col") or "")
        lit = (fm.group("lit") or "").strip()
        if col and lit:
            filters.append((col, lit))
    for fm in _IN_FILTER.finditer(sql):
        col = _col_stem(fm.group("col") or "")
        lits = [x.strip() for x in _LIT_IN.findall(fm.group("body") or "") if x.strip()]
        if col and lits:
            filters.append((col, ", ".join(lits)))
    for fm in _YEAR_FILTER.finditer(sql):
        col = _col_stem(fm.group("col") or "") or "year"
        yr = (fm.group("yr") or "").strip()
        if yr:
            filters.append((col if col.lower() != "order_date" else "year", yr))
    return {
        "agg": agg,
        "metric": metric,
        "filters": filters,
    }


def format_formula_line(
    parsed: dict[str, Any] | None,
    *,
    match_rows: int | None = None,
) -> str:
    """Build compact formula text (not shown in hero UI as of Cycle 89)."""
    if not parsed:
        return ""
    agg = str(parsed.get("agg") or "").upper()
    metric = str(parsed.get("metric") or "").strip()
    if not agg or not metric:
        return ""
    word = _AGG_WORDS.get(agg.lower(), agg.lower())
    if agg == "COUNT" and metric.lower() in {"rows", "*", "1"}:
        light = "COUNT(*)"
        plain = "count of matching rows"
    else:
        light = f"{agg}({metric})"
        plain = f"{word} of {metric}"
    filters = list(parsed.get("filters") or [])
    if filters:
        bits = [f"{c} = {v}" for c, v in filters[:4]]
        plain = f"{plain} filtered to " + "; ".join(bits)
    line = f"{light} — {plain}"
    if match_rows is not None:
        try:
            n = int(match_rows)
        except (TypeError, ValueError):
            n = -1
        if n >= 0:
            line = f"{line} across **{n}** matching rows"
    return line


def build_formula_line(
    executed_sql: str,
    *,
    match_rows: int | None = None,
) -> str:
    """Compact formula line text (kept for tests; not appended to UI)."""
    return format_formula_line(
        parse_aggregate_how(executed_sql), match_rows=match_rows
    )


_EXPLAIN_BLOCK_RE = re.compile(
    r"(?:\n\s*)?^\s*(?:how|explanation|formula)\s*:.*?(?=\n\s*\n|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)

# Unlabeled SQL-ish second lines from Cycle 87/88 / LLM.
_FORMULA_LINE_RE = re.compile(
    r"(?im)^\s*(?:"
    r"(?:AVG|SUM|COUNT|MIN|MAX)\s*\([^)\n]*\)"
    r"(?:\s*[—\-–]\s*.*)?"
    r"|"
    r"(?:AVG|SUM|COUNT|MIN|MAX)\s*\([^)\n]*\)\s+filtered\s+to\b.*"
    r"|"
    r"count of matching rows(?:\s+filtered\s+to\b.*)?"
    r")\s*$"
)


def strip_formula_lines(query_answer: str) -> str:
    """
    Cycle 89: remove labeled How/Explanation blocks and unlabeled
    AVG/SUM/COUNT formula second lines from the hero answer.
    """
    ans = (query_answer or "").rstrip()
    if not ans:
        return query_answer or ""
    base = _EXPLAIN_BLOCK_RE.sub("", ans)
    kept: list[str] = []
    for ln in base.splitlines():
        if _FORMULA_LINE_RE.match(ln.strip()):
            continue
        # Also drop bare "COUNT(*) filtered to …" / "SUM(x) filtered to …"
        if re.match(
            r"(?i)^\s*(?:AVG|SUM|COUNT|MIN|MAX)\s*\([^)]*\)\s*(?:filtered\s+to\b|—|-).*$",
            ln.strip(),
        ):
            continue
        kept.append(ln)
    out = "\n".join(kept).rstrip()
    # Collapse excess blank lines left behind.
    out = re.sub(r"\n{3,}", "\n\n", out).rstrip()
    return out


def ensure_formula_line(
    query_answer: str,
    executed_sql: str = "",
    *,
    match_rows: int | None = None,
) -> str:
    """
    Cycle 89: strip formula lines from hero answers (no longer appends).
    Signature kept so callers (template/orchestrator) stay compatible.
    """
    _ = executed_sql, match_rows
    return strip_formula_lines(query_answer)

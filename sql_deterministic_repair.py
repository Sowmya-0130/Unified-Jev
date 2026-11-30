"""Deterministic SQL repairs before LLM repair (scalar collapse, time predicates)."""
from __future__ import annotations

import json
import re

from question_time import parse_time_window
from sql_catalog import SqlCatalog
from sql_pipeline import SqlValidationResult, validate_sql, _question_expects_scalar_aggregate
from sql_time_repair import try_patch_missing_time_predicate


def _table_keys_from_sql(sql: str, catalog: SqlCatalog) -> list[tuple[str, str]]:
    from sql_time_repair import _RE_BRACKET_TABLE

    keys: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for m in _RE_BRACKET_TABLE.finditer(sql or ""):
        sch, tbl = catalog.resolve_table_key(m.group("sch"), m.group("tbl"))
        if not catalog.has_table(sch, tbl):
            continue
        k = (sch.lower(), tbl.lower())
        if k not in seen:
            seen.add(k)
            keys.append((sch, tbl))
    for m in re.finditer(
        r"\bfrom\s+([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\b",
        sql or "",
        re.IGNORECASE,
    ):
        sch, tbl = catalog.resolve_table_key(m.group(1), m.group(2))
        if not catalog.has_table(sch, tbl):
            continue
        k = (sch.lower(), tbl.lower())
        if k not in seen:
            seen.add(k)
            keys.append((sch, tbl))
    return keys


def _strip_from_table_aliases(sql: str) -> str:
    """
    Remove FROM/JOIN table aliases and rewrite [Alias].[Col] → [Col].
    Prevents validators from mistaking SUM([Alias].[Col]) for a table ref.
    """
    out = (sql or "").strip()
    aliases: set[str] = set()
    for m in re.finditer(
        r"\b(?:FROM|JOIN)\s+\[[^\]]+\]\s*\.\s*\[[^\]]+\]\s+AS\s+\[(?P<a>[^\]]+)\]",
        out,
        re.IGNORECASE,
    ):
        aliases.add(m.group("a"))
    for m in re.finditer(
        r"\b(?:FROM|JOIN)\s+\[[^\]]+\]\s*\.\s*\[[^\]]+\]\s+AS\s+(?P<a>[A-Za-z_][\w]*)\b",
        out,
        re.IGNORECASE,
    ):
        aliases.add(m.group("a"))
    # Drop AS alias on FROM/JOIN only (keep SELECT … AS metric aliases).
    out = re.sub(
        r"(\b(?:FROM|JOIN)\s+\[[^\]]+\]\s*\.\s*\[[^\]]+\])\s+AS\s+\[[^\]]+\]",
        r"\1",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"(\b(?:FROM|JOIN)\s+\[[^\]]+\]\s*\.\s*\[[^\]]+\])\s+AS\s+[A-Za-z_][\w]*\b",
        r"\1",
        out,
        flags=re.IGNORECASE,
    )
    for alias in aliases:
        out = re.sub(
            rf"\[{re.escape(alias)}\]\s*\.\s*",
            "",
            out,
            flags=re.IGNORECASE,
        )
        out = re.sub(
            rf"\b{re.escape(alias)}\s*\.",
            "",
            out,
            flags=re.IGNORECASE,
        )
    return out


def try_collapse_groupby_scalar(sql: str, question: str) -> str | None:
    """Scalar total questions: drop GROUP BY / ORDER BY and keep one aggregate in SELECT."""
    try:
        from question_shape import detect_question_shape, shape_wants_multi_row

        if shape_wants_multi_row(detect_question_shape(question)):
            return None
    except Exception:  # noqa: BLE001
        pass
    if not _question_expects_scalar_aggregate(question):
        return None
    raw = (sql or "").strip()
    if not re.search(r"\bgroup\s+by\b", raw, re.IGNORECASE):
        return None
    if not re.search(r"\b(sum|count|avg|min|max)\s*\(", raw, re.IGNORECASE):
        return None
    collapsed = re.sub(
        r"\bgroup\s+by\b.*?(?=\border\s+by\b|\bhaving\b|;|$)",
        "",
        raw,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    # Dimension ORDER BY is invalid once GROUP BY is removed.
    collapsed = re.sub(
        r"\border\s+by\b.*?(?=;|$)",
        "",
        collapsed,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    m = re.search(r"\bselect\b(.*?)\bfrom\b", collapsed, re.IGNORECASE | re.DOTALL)
    if not m:
        return _strip_from_table_aliases(collapsed).strip().rstrip(";").strip()
    agg = re.search(
        r"((?:sum|count|avg|min|max)\s*\(\s*[^)]+\s*\)(?:\s+as\s+[A-Za-z_][\w]*)?)",
        m.group(1),
        re.IGNORECASE,
    )
    if not agg:
        return _strip_from_table_aliases(collapsed).strip().rstrip(";").strip()
    from_m = re.search(r"\bfrom\b", collapsed[m.end() - 4 :], re.IGNORECASE)
    if not from_m:
        return _strip_from_table_aliases(collapsed).strip().rstrip(";").strip()
    tail = collapsed[m.end() - 4 + from_m.start() :]
    rebuilt = f"SELECT {agg.group(1)} {tail}".strip()
    return _strip_from_table_aliases(rebuilt).rstrip(";").strip()


def try_collapse_union_scalar(sql: str, question: str) -> str | None:
    """Scalar/row-count questions: keep one COUNT/SUM branch — drop UNION fan-out."""
    try:
        from question_shape import detect_question_shape, shape_wants_multi_row

        if shape_wants_multi_row(detect_question_shape(question)):
            return None
    except Exception:  # noqa: BLE001
        pass
    if not _question_expects_scalar_aggregate(question):
        return None
    raw = (sql or "").strip()
    if not re.search(r"\bunion\b", raw, re.I):
        return None
    parts = [
        p.strip().rstrip(";")
        for p in re.split(r"\bunion\s+all\b|\bunion\b", raw, flags=re.I)
        if p and p.strip()
    ]
    if len(parts) < 2:
        return None
    q_l = (question or "").lower()
    best = parts[0]
    for part in parts:
        # Prefer the branch whose FROM table is named in the question.
        m = re.search(
            r"\bfrom\s+\[(?P<sch>[^\]]+)\]\s*\.\s*\[(?P<tbl>[^\]]+)\]",
            part,
            re.I,
        )
        if not m:
            continue
        sch, tbl = m.group("sch").lower(), m.group("tbl").lower()
        if sch.replace("_", " ") in q_l or tbl.replace("_", " ") in q_l or tbl in q_l:
            if re.search(r"\b(count|sum|avg)\s*\(", part, re.I):
                return part
            best = part
    if re.search(r"\b(count|sum|avg)\s*\(", best, re.I):
        return best
    return parts[0]


_RE_AGG_FN = re.compile(r"\b(?P<fn>AVG|SUM|MIN|MAX)\s*\(", re.IGNORECASE)
_RE_ALREADY_TRY_CAST = re.compile(r"\bTRY_CAST\s*\(", re.IGNORECASE)
_RE_PLAIN_CAST = re.compile(r"(?<!TRY_)CAST\s*\(", re.IGNORECASE)


def _balanced_paren_arg(sql: str, open_paren_idx: int) -> tuple[str, int] | None:
    """Return (inner_arg, end_idx_exclusive) for '(…)' starting at open_paren_idx."""
    if open_paren_idx < 0 or open_paren_idx >= len(sql) or sql[open_paren_idx] != "(":
        return None
    depth = 0
    for i in range(open_paren_idx, len(sql)):
        ch = sql[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return sql[open_paren_idx + 1 : i], i + 1
    return None


def _sanitize_numeric_expr(arg: str) -> str:
    """
    Wrap a column/expression so dirty nvarchar (%, commas, blanks) become NULL
    via TRY_CAST rather than hard CAST failures (8114/8117).
    """
    a = (arg or "").strip()
    if not a:
        return a
    if _RE_ALREADY_TRY_CAST.search(a) and not _RE_PLAIN_CAST.search(a):
        return a
    # Strip CAST(... AS type) shell → inner expr, then TRY_CAST.
    m = re.match(
        r"(?is)^CAST\s*\(\s*(.+)\s+AS\s+\w+(?:\s*\([^)]*\))?\s*\)$",
        a,
    )
    if m:
        a = m.group(1).strip()
    # Percent / thousands separators common in stringish numeric columns.
    cleaned = (
        f"REPLACE(REPLACE(REPLACE(LTRIM(RTRIM(CAST({a} AS NVARCHAR(64)))), "
        f"N'%', N''), N',', N''), N' ', N'')"
    )
    return f"TRY_CAST({cleaned} AS FLOAT)"


def try_patch_numeric_try_cast(sql: str) -> str | None:
    """
    Cycle 82: AVG/SUM/MIN/MAX on nvarchar → TRY_CAST-safe aggregate.
    Catalog-agnostic; no table/column hardcoding. Handles nested CAST(...).
    """
    raw = (sql or "").strip()
    if not raw or not _RE_AGG_FN.search(raw):
        return None
    out: list[str] = []
    pos = 0
    changed = False
    for m in _RE_AGG_FN.finditer(raw):
        open_idx = m.end() - 1
        bal = _balanced_paren_arg(raw, open_idx)
        if not bal:
            continue
        arg, end = bal
        fn = m.group("fn")
        out.append(raw[pos : m.start()])
        arg_s = arg.strip()
        if _RE_ALREADY_TRY_CAST.search(arg_s) and not _RE_PLAIN_CAST.search(arg_s):
            out.append(raw[m.start() : end])
        else:
            new_arg = _sanitize_numeric_expr(arg_s)
            if new_arg != arg_s:
                changed = True
                out.append(f"{fn}({new_arg})")
            else:
                out.append(raw[m.start() : end])
        pos = end
    if not changed:
        return None
    out.append(raw[pos:])
    return "".join(out)


def apply_deterministic_sql_repairs(
    sql: str,
    question: str,
    catalog: SqlCatalog,
    *,
    vr: SqlValidationResult | None = None,
    sql_tool_body: str | None = None,
) -> str | None:
    """Return improved SQL or None if no change."""
    vr = vr or validate_sql(sql, catalog, question=question)
    current = (sql or "").strip()
    if not current:
        return None
    candidate = current

    if re.search(r"\bunion\b", current, re.I):
        collapsed_u = try_collapse_union_scalar(current, question)
        if collapsed_u and collapsed_u != current:
            candidate = collapsed_u

    if vr.error_class == "unrequested_fanout" or re.search(r"\bgroup\s+by\b", candidate, re.I):
        collapsed = try_collapse_groupby_scalar(candidate, question)
        if collapsed and collapsed != candidate:
            candidate = collapsed

    if parse_time_window(question or ""):
        tw_pat = try_patch_missing_time_predicate(candidate, question, catalog)
        if tw_pat:
            candidate = tw_pat

    # Cycle 82: ODBC 8117/8114 or proactive safe cast on AVG/SUM of stringish cols.
    from sql_tool_outcome import is_numeric_cast_error_body

    if is_numeric_cast_error_body(sql_tool_body or "") or is_numeric_cast_error_body(
        getattr(vr, "message", "") or ""
    ):
        casted = try_patch_numeric_try_cast(candidate)
        if casted and casted != candidate:
            candidate = casted

    return candidate if candidate != current else None


def repair_sql_until_valid(
    sql: str | None,
    question: str | None,
    catalog: SqlCatalog,
) -> tuple[str | None, str | None]:
    """Like run_validated_sql inner loop — returns (executable, normalized)."""
    current = (sql or "").strip()
    if not current:
        return None, None
    for _ in range(4):
        # Always try catalog-driven shape repairs before giving up on parse/union.
        nxt_pre = apply_deterministic_sql_repairs(current, question or "", catalog)
        if nxt_pre and nxt_pre != current:
            current = nxt_pre
        vr = validate_sql(current, catalog, question=question)
        if vr.ok:
            out = vr.normalized_sql or current
            return out, out
        nxt = apply_deterministic_sql_repairs(current, question or "", catalog, vr=vr)
        if not nxt or nxt == current:
            if parse_time_window(question or ""):
                nxt = try_patch_missing_time_predicate(current, question or "", catalog)
            if not nxt or nxt == current:
                break
        current = nxt
    return None, None


def patch_generator_sql_deterministic(
    sg_out: str,
    question: str,
    sql_tool_body: str,
    catalog: SqlCatalog,
) -> str | None:
    from jev_trace import trace_stdout
    from sql_execute_step import parse_sql_generator_query
    from sql_tool_outcome import is_numeric_cast_error_body

    sql = parse_sql_generator_query(sg_out)
    if not sql:
        # Execute-error path: body may be plain ODBC text; SQL lives in sg_out JSON only.
        trace_stdout("SQL deterministic repair: skip (no sql_query in generator output)")
        return None
    vr = validate_sql(sql, catalog, question=question)
    repaired = apply_deterministic_sql_repairs(
        sql, question, catalog, vr=vr, sql_tool_body=sql_tool_body
    )
    # Cycle 82: execute-time numeric cast errors — force TRY_CAST even if validate ok.
    if not repaired and is_numeric_cast_error_body(sql_tool_body or ""):
        repaired = try_patch_numeric_try_cast(sql)
    if not repaired:
        keys = _table_keys_from_sql(sql, catalog)
        trace_stdout(
            f"SQL deterministic repair: skip class={vr.error_class!s} "
            f"tables={len(keys)} time_q={bool(parse_time_window(question))}"
        )
        return None
    vr2 = validate_sql(repaired, catalog, question=question)
    if not vr2.ok:
        # TRY_CAST patches stay valid under catalog checks; if not, skip.
        trace_stdout(f"SQL deterministic repair: patched still invalid ({vr2.error_class})")
        return None
    reason = "numeric_try_cast" if is_numeric_cast_error_body(sql_tool_body or "") else str(
        vr.error_class
    )
    trace_stdout(f"SQL deterministic repair: ok ({reason} → valid)")
    return json.dumps({"sql_query": repaired})


def recover_last_generator_sql(transcript: list, question: str, catalog: SqlCatalog) -> str | None:
    """After empty generator reply, reuse last non-empty SQL with deterministic repairs."""
    from sql_execute_step import parse_sql_generator_query

    for msg in reversed(transcript or []):
        if msg.get("name") != "Sql_Generator":
            continue
        sql = parse_sql_generator_query(msg.get("content"))
        if not sql:
            continue
        fixed, _ = repair_sql_until_valid(sql, question, catalog)
        if fixed:
            return json.dumps({"sql_query": fixed})
    return None
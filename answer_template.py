"""Deterministic SQL result → Insight JSON (no LLM) for simple shapes."""
from __future__ import annotations

import json
import re
from typing import Any

from ui_sanitize import escape_html

# Bump when answer shape changes — invalidates semantic/S3 cache entries.
ANSWER_FORMAT_VERSION = "chat-v3"


def _parse_rows(payload: str) -> list[dict[str, Any]] | None:
    text = (payload or "").strip()
    if not text or "sql_pipeline_error" in text[:200]:
        return None
    if text.startswith("An error occurred") or text.startswith("Query blocked"):
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(data, list):
        return data
    return None


def _scalar_from_row(row: dict[str, Any]) -> float | int | None:
    if len(row) != 1:
        return None
    val = next(iter(row.values()))
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return val
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def build_insight_from_sql_result(
    result_payload: str,
    executed_sql: str,
    *,
    question: str | None = None,
    columns: list[str] | None = None,
) -> dict[str, Any] | None:
    rows = _parse_rows(result_payload)
    if rows is None:
        return None
    ex = (executed_sql or "").strip()
    if not ex:
        return None
    _q_override = (question or "").strip() or None
    _cols_override = list(columns) if columns else None

    if not rows:
        return {
            "query_answer": (
                "I looked that up, but I couldn't find any matching rows for that. "
                "Try a slightly different name, a broader time range, or rephrase — "
                "I'm happy to dig again."
            ),
            "inference": "The query returned zero rows (not served from cache).",
            "executed_sql": ex,
            "python_code": None,
        }

    if len(rows) == 1:
        row = rows[0]
        null_or_zero = all(
            v is None or (isinstance(v, (int, float)) and float(v) == 0.0)
            for v in row.values()
        )
        has_count_zero = any(
            k.lower().find("count") >= 0 and v in (0, 0.0, "0")
            for k, v in row.items()
        )
        scalar = _scalar_from_row(row)
        if scalar is None and (null_or_zero or has_count_zero):
            return {
                "query_answer": (
                    "I looked that up, but I couldn't find any matching rows for that. "
                    "Try a slightly different name, a broader time range, or rephrase — "
                    "I'm happy to dig again."
                ),
                "inference": "No rows or NULL aggregates for the given filters.",
                "executed_sql": ex,
                "python_code": None,
            }
        if scalar is None and len(row) == 1 and next(iter(row.values())) is None:
            return {
                "query_answer": (
                    "I looked that up, but I couldn't find any matching rows for that. "
                    "Try a slightly different name, a broader time range, or rephrase — "
                    "I'm happy to dig again."
                ),
                "inference": "Aggregate returned NULL (no matching rows).",
                "executed_sql": ex,
                "python_code": None,
            }
        if scalar is not None:
            from sql_pipeline import validate_insight_schema

            if float(scalar) == 0.0 and _aggregate_empty(ex):
                return {
                    "query_answer": (
                        "I looked that up, but I couldn't find any matching rows for that. "
                        "Try a slightly different name, a broader time range, or rephrase — "
                        "I'm happy to dig again."
                    ),
                    "inference": "Aggregate is zero (no matching rows for the filters).",
                    "executed_sql": ex,
                    "python_code": None,
                }
            question = _q_override or _request_question()
            try:
                from question_shape import detect_question_shape, shape_wants_multi_row

                # Cycle 72: top-N / list / breakdown must not collapse to scalar prose.
                if shape_wants_multi_row(detect_question_shape(question)):
                    if len(row) > 1:
                        prose = format_dynamic_answer(
                            question, rows, columns=_cols_override
                        )
                        out = {
                            "query_answer": prose,
                            "inference": (
                                f"Formatted {len(rows)} row(s) using columns "
                                "requested in the question."
                            ),
                            "executed_sql": ex,
                            "python_code": None,
                        }
                        if validate_insight_schema(out):
                            return None
                        return out
                    # Single numeric column for a list-shaped ask → refuse scalar.
                    return None
            except Exception:  # noqa: BLE001
                pass
            from sql_how_calculated import ensure_formula_line

            qa = format_prose_scalar(question, scalar)
            # Cycle 89: strip any SQL-like formula second lines from hero answer.
            qa = ensure_formula_line(qa, ex)
            out = {
                "query_answer": qa,
                "inference": "Single-value result from executed SQL.",
                "executed_sql": ex,
                "python_code": None,
            }
            if validate_insight_schema(out):
                return None
            return out

    # Multi-column or multi-row: format from question + actual result keys (no hardcoded roles).
    # Cycle 77: ≥2 rows with labels always list-format (never drop to scalar Insight).
    question = _q_override or _request_question()
    multi = len(rows) >= 2 and (
        _is_simple_list(rows)
        or any(_primary_text_value(r) for r in rows[:5])
    )
    try:
        from question_shape import detect_question_shape, shape_wants_multi_row

        if shape_wants_multi_row(detect_question_shape(question)) and len(rows) >= 1:
            multi = True
    except Exception:  # noqa: BLE001
        pass
    if (len(rows) == 1 and len(rows[0]) > 1) or multi:
        prose = format_dynamic_answer(question, rows, columns=_cols_override)
        from sql_pipeline import validate_insight_schema

        out = {
            "query_answer": prose,
            "inference": (
                f"Formatted {len(rows)} row(s) using columns requested in the question."
            ),
            "executed_sql": ex,
            "python_code": None,
        }
        if validate_insight_schema(out):
            return None
        return out

    return None


def should_prefer_template_insight(result_payload: str) -> bool:
    """Prefer deterministic formatter when rows include text dimensions."""
    rows = _parse_rows(result_payload)
    if not rows:
        return False
    return any(_primary_text_value(row) is not None for row in rows)


def insight_missing_row_text(
    query_answer: str,
    result_payload: str,
    question: str | None = None,
) -> bool:
    """True when answer dropped labeled rows, requested columns, or collapsed multi-row."""
    if not answer_covers_all_rows(query_answer, result_payload):
        return True
    rows = _parse_rows(result_payload)
    if not rows:
        return False
    q = question if question is not None else _request_question()
    missing = missing_requested_column_values(q, query_answer, rows)
    if missing:
        return True
    # Only enforce primary-text presence for columns the question asked for.
    selected = set(select_output_columns(q, list(rows[0].keys())))
    qa = (query_answer or "").lower()
    for row in rows:
        text = _primary_text_value(row)
        if not text:
            continue
        if text[0] not in selected:
            continue
        if text[1].lower() not in qa:
            return True
    return False


def _format_number(val: float | int) -> str:
    if isinstance(val, float) and val == int(val):
        return str(int(val))
    if isinstance(val, float):
        # Cycle 79: ratings/avgs → 2dp (3.93 not 3.933333); keep trim of trailing zeros.
        rounded = round(val, 2)
        if rounded == int(rounded):
            return str(int(rounded))
        return f"{rounded:.2f}".rstrip("0").rstrip(".")
    return str(val)


def _format_number_locale(val: float | int) -> str:
    s = _format_number(val)
    if "." in s:
        whole, frac = s.split(".", 1)
    else:
        whole, frac = s, ""
    neg = whole.startswith("-")
    if neg:
        whole = whole[1:]
    with_commas = f"{int(whole):,}" if whole.isdigit() else whole
    out = f"{'-' if neg else ''}{with_commas}"
    return f"{out}.{frac}" if frac else out


def _human_label_column(col_name: str) -> str:
    name = (col_name or "").replace("_", " ").strip()
    if not name:
        return "Value"
    return name.title()


def _primary_text_value(row: dict[str, Any]) -> tuple[str, str] | None:
    """Prefer non-date string columns (question-selected later); never treat dates as the label."""
    for k, v in row.items():
        if v is None:
            continue
        if isinstance(v, str) and v.strip() and not _is_dateish_column(k, v):
            return k, v.strip()
    for k, v in row.items():
        if v is None:
            continue
        if isinstance(v, str) and v.strip():
            return k, v.strip()
    return None


def _human_metric_label(col_name: str) -> str:
    name = (col_name or "").replace("_", " ").strip()
    low = name.lower()
    if "total" in low and "amount" in low:
        return "total order amount"
    if low in ("total", "sum", "metric"):
        return "total"
    return name.lower() if name else "result"


def _request_question() -> str:
    try:
        from jev_trace import get_request_question

        return (get_request_question() or "").strip()
    except ImportError:
        return ""


def format_prose_from_row(question: str, row: dict[str, Any]) -> str:
    """Chat-style answer from one result row — delegates to question-aware formatter."""
    return format_dynamic_answer(question, [row])


def format_prose_scalar(question: str, scalar: float | int) -> str:
    val = _format_number_locale(scalar)
    q = (question or "").strip().rstrip("?").strip()
    # Cycle 81: natural chat fallback (no "Based on the database…").
    if q:
        low = q.lower()
        if re.search(r"\b(how many|number of|count)\b", low):
            return f"There are **{val}** in total."
        if re.search(r"\b(combined|total|sum)\b", low):
            return f"The total comes to **{val}**."
        if re.search(r"\b(average|avg|mean)\b", low):
            return f"The average is **{val}**."
        return f"Here's what I found: **{val}**."
    return f"Here's what I found: **{val}**."


def _primary_numeric_value(row: dict[str, Any]) -> float | int | None:
    """Prefer count/units/qty metrics, then amount/total, then first number."""
    preferred: list[tuple[int, Any]] = []
    for k, v in row.items():
        if v is None or isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        kl = k.lower()
        rank = 50
        if any(t in kl for t in ("count", "units", "qty", "quantity", "sold")):
            rank = 0
        elif any(t in kl for t in ("amount", "total", "sum", "revenue", "metric")):
            rank = 10
        preferred.append((rank, v))
    if not preferred:
        return None
    preferred.sort(key=lambda x: x[0])
    return preferred[0][1]


def _col_label_tokens(col: str) -> list[str]:
    return [t for t in re.split(r"[_\s]+", (col or "").lower()) if t]


def _phrase_in_question(phrase: str, question_l: str) -> bool:
    """Whole-word / whole-phrase match; allow light singular/plural (client↔clients)."""
    p = (phrase or "").strip().lower()
    if not p or not question_l:
        return False
    if " " in p:
        return p in question_l
    if re.search(rf"\b{re.escape(p)}\b", question_l):
        return True
    # Never plural-expand order↔orders (Order_Id leak — Cycle 62/76).
    if p in ("order", "orders", "id", "ids"):
        return False
    # Cycle 77: client ↔ clients for asked-field unlock.
    if len(p) >= 4 and not p.endswith("s"):
        if re.search(rf"\b{re.escape(p)}s\b", question_l):
            return True
    if len(p) >= 5 and p.endswith("s") and re.search(
        rf"\b{re.escape(p[:-1])}\b", question_l
    ):
        return True
    return False


def _column_question_score(
    col: str,
    question_l: str,
    *,
    peer_columns: list[str] | None = None,
) -> int:
    """
    Score how strongly the user asked for this result column.
    Word-boundary matching. If several result columns share a first token
    (Order_Id / Order_Date) and only that first token matched ('chronological
    order'), require a later-token hit — otherwise Order_Id leaks. Unique
    prefixes like Units_Sold still unlock from 'units' alone.
    """
    if not question_l or not col:
        return 0
    tokens = _col_label_tokens(col)
    if not tokens:
        return 0
    label = " ".join(tokens)
    score = 0
    matched_idxs: list[int] = []

    if label and _phrase_in_question(label, question_l):
        return 20 + 3 * len(tokens)

    for i, t in enumerate(tokens):
        if len(t) < 2:
            continue
        matched = False
        if _phrase_in_question(t, question_l):
            score += 3
            matched = True
        else:
            for syn in _token_paraphrases(t):
                if syn == t:
                    continue
                if _phrase_in_question(syn, question_l):
                    score += 2
                    matched = True
                    break
        if matched:
            matched_idxs.append(i)

    if not matched_idxs:
        return 0
    # Cycle 76: never unlock Order_Id/Order_ID from "order"/"chronological order" alone.
    if len(tokens) >= 2 and tokens[-1] in ("id", "ids") and matched_idxs == [0]:
        return 0
    if len(tokens) >= 2 and matched_idxs == [0]:
        first = tokens[0]
        peers = peer_columns or []
        siblings = [
            c
            for c in peers
            if (toks := _col_label_tokens(c)) and toks[0] == first
        ]
        if len(siblings) >= 2:
            return 0
    return score


def _token_paraphrases(token: str) -> tuple[str, ...]:
    """Generic English paraphrases for a column-name token (from the token itself)."""
    t = (token or "").lower()
    table = {
        "name": ("name", "names", "titled", "called"),
        "product": ("product", "products", "item", "items"),
        "amount": ("amount", "amounts", "total", "value", "price", "cost"),
        "total": ("total", "sum", "amount"),
        "date": ("date", "dates", "day", "when", "chronological", "time"),
        "category": ("category", "categories", "type", "group"),
        "count": ("count", "counts", "number", "how many", "units", "qty", "quantity", "sold"),
        "units": ("units", "unit", "qty", "quantity", "sold", "how many", "count"),
        "qty": ("qty", "quantity", "units", "count", "how many"),
        "quantity": ("quantity", "qty", "units", "count", "how many"),
        "customer": ("customer", "customers", "client", "buyer"),
        "region": ("region", "regions", "area"),
        "id": ("id", "identifier", "number"),
    }
    return table.get(t, (t,))


def _field_phrases_from_question(question: str) -> list[str]:
    """
    Pull field-request phrases from the question (dynamic, not a column whitelist).
    e.g. 'with the product name and amount' → ['product name', 'amount']
    """
    q = (question or "").strip()
    if not q:
        return []
    phrases: list[str] = []
    # 'with/showing/include …' clause
    for m in re.finditer(
        r"\b(?:with|showing|include|including|display|list)\s+(?:the\s+)?(.+?)"
        r"(?=\s+for\s+each\b|\s+in\s+\w|\s+ordered\b|\s+sorted\b|\s*\?|$)",
        q,
        flags=re.I,
    ):
        chunk = m.group(1).strip(" .,;:")
        for part in re.split(r"\s*(?:,|\band\b|\bplus\b)\s*", chunk, flags=re.I):
            p = re.sub(r"^(?:the|a|an)\s+", "", part.strip(), flags=re.I)
            p = re.sub(r"\s+for\s+each$", "", p, flags=re.I).strip()
            if 1 <= len(p.split()) <= 4 and len(p) >= 3:
                phrases.append(p.lower())
    # 'per X' / 'by X' / 'each X'
    for m in re.finditer(r"\b(?:per|by|each)\s+([a-z][a-z0-9_\s]{1,40})", q, flags=re.I):
        p = m.group(1).strip().lower()
        if p and p not in ("each", "order", "them", "row"):
            phrases.append(p.split()[0] if len(p.split()) > 2 else p)
    return list(dict.fromkeys(phrases))


def _phrase_matches_column(phrase: str, col: str) -> bool:
    """Map a question field phrase onto a result column key (token overlap)."""
    ph_toks = set(re.findall(r"[a-z0-9]+", (phrase or "").lower()))
    col_toks = set(_col_label_tokens(col))
    label = " ".join(_col_label_tokens(col))
    if not ph_toks or not col_toks:
        return False
    if phrase == label:
        return True
    if ph_toks <= col_toks:
        return True
    if len(ph_toks) >= 2 and len(ph_toks & col_toks) >= 2:
        return True
    # Single-word field ('amount') → column containing that token.
    if len(ph_toks) == 1 and next(iter(ph_toks)) in col_toks:
        return True
    # Paraphrase bridge: question 'amount' ↔ column token 'total'
    for ct in col_toks:
        for syn in _token_paraphrases(ct):
            if syn in ph_toks:
                return True
    return False


def select_output_columns(question: str, columns: list[str]) -> list[str]:
    """
    Only columns the user asked for (question↔result keys).
    1) Match explicit field phrases from the question to result keys.
    2) Else score columns against the question (word-boundary).
    3) If still empty, fall back to all result keys.
    """
    cols = [c for c in columns if c]
    if not cols:
        return []
    q = (question or "").lower()
    phrases = _field_phrases_from_question(question)
    phrase_hits: list[str] = []
    if phrases:
        for col in cols:
            if any(_phrase_matches_column(ph, col) for ph in phrases):
                phrase_hits.append(col)
        if re.search(r"\b(chronological|by\s+date|newest|oldest|dated)\b", q):
            for col in cols:
                if col not in phrase_hits and _is_dateish_column(col, None):
                    phrase_hits.append(col)
    # Full-question scores catch measures ('units'/'how many') outside 'with …' clauses.
    scored_hits = [
        c for c in cols if _column_question_score(c, q, peer_columns=cols) > 0
    ]
    merged = list(dict.fromkeys([*phrase_hits, *scored_hits]))
    # Cycle 77/81: which/who + entity noun → keep identity *_name / label columns
    # (departments+budgets, products+amount, funds+ratio, …) — never metrics alone.
    if re.search(r"\b(which|who|what)\b", q) and re.search(
        r"\b(client|customer|company|employee|vendor|partner|department|product|"
        r"fund|category|document|region|item|sku)s?\b",
        q,
    ):
        for col in cols:
            toks = _col_label_tokens(col)
            kl = (col or "").lower()
            if toks and ("name" in toks or kl.endswith("_name") or kl == "name"):
                if col not in merged:
                    merged.insert(0, col)
            elif toks and any(
                t in toks for t in ("department", "product", "category", "fund", "type")
            ):
                if col not in merged and not any(
                    m in kl for m in ("amount", "budget", "total", "ratio", "count", "avg")
                ):
                    merged.insert(0, col)
    # "largest/highest … budgets/amounts" still needs the subject name column.
    if re.search(r"\b(largest|highest|top|biggest)\b", q) and re.search(
        r"\b(budget|amount|revenue|sales|expense|ratio)s?\b", q
    ):
        for col in cols:
            toks = _col_label_tokens(col)
            kl = (col or "").lower()
            if toks and ("name" in toks or kl.endswith("_name")):
                if col not in merged:
                    merged.insert(0, col)
    return merged if merged else cols


def _format_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, (int, float)):
        return _format_number_locale(val)
    return escape_html(str(val).strip())


def _is_dateish_column(col: str, val: Any) -> bool:
    kl = (col or "").lower()
    if "date" in kl or kl.endswith("_at") or "time" in kl:
        return True
    if isinstance(val, str) and re.match(r"^\d{4}-\d{2}-\d{2}", val.strip()):
        return True
    return False


def _friendly_date(val: Any) -> str:
    """ISO date → 'Jan 1, 2025' for chat-style readability."""
    s = str(val or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if not m:
        return escape_html(s)
    months = (
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    )
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if 1 <= mo <= 12:
        return f"{months[mo - 1]} {d}, {y}"
    return escape_html(s)


def _conversational_intro(question: str, n_rows: int, selected: list[str]) -> str:
    """Short ChatGPT-style lead-in (no echo of the full user question)."""
    q = (question or "").lower()
    if n_rows <= 0:
        return "I couldn't find matching rows for that."
    chrono = bool(re.search(r"\b(chronological|by\s+date|newest|oldest)\b", q))
    has_date = any(_is_dateish_column(c, None) for c in selected)
    top_n = bool(re.search(r"\btop\s+\d+\b", q))
    by_amount = bool(
        re.search(r"\b(amount|revenue|sales|total)\b", q)
        and re.search(r"\b(product|item|order)\b", q)
    )
    if n_rows == 1:
        return "Here's what I found:"
    if top_n and by_amount:
        return f"By order amount, the top **{n_rows}** are:"
    if top_n:
        return f"Here are the top **{n_rows}**, ranked:"
    if chrono or has_date:
        return f"Here are **{n_rows}** results, in order:"
    return f"Here are **{n_rows}** matching results:"


def _format_one_dynamic_row(row: dict[str, Any], columns: list[str]) -> str:
    """
    Chat-style row: **Name** — **amount** · Jan 1, 2025
    (only selected columns; no unasked ids).
    """
    present = [(c, row.get(c)) for c in columns if c in row and row.get(c) is not None]
    if not present:
        present = [(k, v) for k, v in row.items() if v is not None]
    if not present:
        return ""

    text_vals: list[str] = []
    num_vals: list[str] = []
    date_vals: list[str] = []
    other: list[str] = []

    for col, val in present:
        if _is_dateish_column(col, val):
            date_vals.append(_friendly_date(val))
            continue
        if isinstance(val, str) and val.strip():
            text_vals.append(f"**{escape_html(val.strip())}**")
            continue
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            num_vals.append(f"**{_format_cell(val)}**")
            continue
        cell = _format_cell(val)
        if cell:
            other.append(f"{escape_html(_human_label_column(col))}: **{cell}**")

    # Category + count: **Electronics**: 50
    if len(text_vals) == 1 and len(num_vals) == 1 and not date_vals and not other:
        num_raw = next(v for _c, v in present if isinstance(v, (int, float)) and not isinstance(v, bool))
        return f"{text_vals[0]}: {_format_cell(num_raw)}"

    parts: list[str] = []
    if text_vals and num_vals:
        parts.append(f"{text_vals[0]} — {num_vals[0]}")
        parts.extend(text_vals[1:])
        parts.extend(num_vals[1:])
    else:
        parts.extend(text_vals)
        parts.extend(num_vals)
    parts.extend(other)
    body = " · ".join(parts) if parts else ""
    if date_vals:
        body = f"{body} · {date_vals[0]}" if body else date_vals[0]
    return body


def format_dynamic_answer(
    question: str,
    rows: list[dict[str, Any]],
    *,
    columns: list[str] | None = None,
) -> str:
    """
    ChatGPT/Claude-style answer: short intro + numbered list of asked fields only.
    Optional `columns` forces asked-fields-only (Format Auditor re-emit).
    """
    if not rows:
        return (
            "I couldn't find matching rows on this lookup. "
            "Try a different name, time range, or rephrase the question."
        )
    available = list(rows[0].keys())
    if columns:
        selected = [c for c in columns if c in available] or select_output_columns(
            question, available
        )
    else:
        selected = select_output_columns(question, available)
    intro = _conversational_intro(question, len(rows), selected)
    lines: list[str] = [intro, ""]
    for i, row in enumerate(rows, start=1):
        line = _format_one_dynamic_row(row, selected)
        if not line:
            continue
        if len(rows) > 1:
            lines.append(f"{i}. {line}")
        else:
            lines.append(line)
    return "\n".join(lines) if len(lines) > 2 else (lines[0] if lines else "No matching rows were found.")


def missing_requested_column_values(
    question: str,
    answer: str,
    rows: list[dict[str, Any]],
) -> list[str]:
    """
    Columns the question asked for whose values are absent from the answer.
    Returns column names that appear missing (for S13 reject reasons).
    """
    if not rows:
        return []
    selected = select_output_columns(question, list(rows[0].keys()))
    qa = (answer or "").lower()
    if not qa:
        return list(selected)
    missing: list[str] = []
    # Sample up to first 8 rows for grounding (list answers).
    sample = rows[:8]
    for col in selected:
        # Date-only extras are soft; name/amount style string/number must appear.
        vals = []
        for row in sample:
            v = row.get(col)
            if v is None:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                vals.append(_format_number_locale(v).lower())
                vals.append(str(int(v) if float(v) == int(v) else v))
            else:
                s = str(v).strip()
                if s:
                    vals.append(s.lower())
                    # Chat-friendly dates (Jan 1, 2025) still count as grounding.
                    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
                        friendly = _friendly_date(v).lower()
                        if friendly and friendly not in vals:
                            vals.append(friendly)
        if not vals:
            continue
        # Require at least one sample value for this column in the answer.
        if not any(v and v in qa for v in vals):
            # Soft-skip pure date columns if chronological context is present.
            if _is_dateish_column(col, sample[0].get(col)) and (
                "date" in qa
                or re.search(r"\d{4}-\d{2}-\d{2}", qa)
                or re.search(
                    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b",
                    qa,
                )
            ):
                if any(v in qa for v in vals):
                    continue
            missing.append(col)
    return missing


def format_grouped_list(question: str, rows: list[dict[str, Any]]) -> str:
    """Multi-row list — uses question-aware dynamic column mapping."""
    return format_dynamic_answer(question, rows)


def answer_covers_all_rows(answer: str, result_payload: str) -> bool:
    """
    Grounding check: multi-row DB results must appear in the answer.
    Reject single-number answers when the DB returned multiple labeled rows.
    """
    rows = _parse_rows(result_payload)
    if not rows or len(rows) < 2:
        return True
    qa = (answer or "").strip()
    if not qa:
        return False
    # Classic collapse: "The answer is 25" / "the result is" with many categories.
    if re.search(
        r"(?i)\b(?:the answer is|the result is|that comes to)\b", qa
    ) and len(rows) >= 2:
        labeled = sum(1 for r in rows if _primary_text_value(r))
        if labeled >= 2:
            return False
    missing = 0
    for row in rows:
        text = _primary_text_value(row)
        if not text:
            continue
        if text[1].lower() not in qa.lower():
            missing += 1
    # Allow missing at most 0 when we have clear labels.
    labeled_n = sum(1 for r in rows if _primary_text_value(r))
    if labeled_n >= 2 and missing > 0:
        return False
    return True


_AGG_EMPTY_RE = re.compile(r"\b(SUM|COUNT|AVG|MIN|MAX)\s*\(", re.IGNORECASE)


def _aggregate_empty(executed_sql: str) -> bool:
    return bool(_AGG_EMPTY_RE.search(executed_sql or ""))


def _is_simple_list(rows: list[dict[str, Any]]) -> bool:
    if len(rows) > 100:
        return False
    for row in rows:
        if len(row) > 6:
            return False
        for v in row.values():
            if isinstance(v, str) and len(v) > 120:
                return False
    return True
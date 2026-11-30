"""Align natural-language SQL questions with live catalog tokens (no domain hardcoding)."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

# Common English / analytics words — never treat as catalog table hits alone.
_STOP_TOKENS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "what",
        "how",
        "many",
        "rows",
        "row",
        "data",
        "email",
        "table",
        "tables",
        "order",
        "orders",
        "total",
        "sum",
        "amount",
        "amounts",
        "last",
        "each",
        "per",
        "client",
        "clients",
        "region",
        "name",
        "product",
        "products",
        "show",
        "all",
        "count",
        "number",
        "value",
        "values",
        "list",
        "into",
        "over",
        "under",
        "between",
        "where",
        "when",
        "which",
        "whose",
        "were",
        "been",
        "have",
        "has",
        "had",
        "month",
        "months",
        "year",
        "years",
        "date",
        "time",
    }
)


def normalize_question_for_sql(question: str, catalog: Any | None = None) -> str:
    """
    Expand typos/aliases using the live catalog only.
    Original user wording is unchanged elsewhere; use only for SQL path + validation.
    """
    q = (question or "").strip()
    if not q:
        return q
    cat = catalog
    if cat is None:
        try:
            from sql_catalog import get_catalog_readonly

            cat = get_catalog_readonly()
        except Exception:  # noqa: BLE001
            return q
    return _expand_from_catalog(q, cat)


def _token_similarity(a: str, b: str) -> float:
    a, b = (a or "").lower(), (b or "").lower()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if len(a) >= 5 and (a in b or b in a):
        return 0.95
    return SequenceMatcher(None, a, b).ratio()


def _question_tokens(q: str) -> list[str]:
    return [t for t in re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", q or "") if t]


def _table_entries(catalog: Any) -> list[tuple[tuple[str, str], str, str]]:
    tables = getattr(catalog, "tables", None) or {}
    display = getattr(catalog, "display_names", {}) or {}
    out: list[tuple[tuple[str, str], str, str]] = []
    for key in tables:
        sch, tbl = display.get(key, (key[0], key[1]))
        out.append((key, sch, tbl))
    return out


def _rewrite_typos_from_catalog(q: str, catalog: Any) -> str:
    """Replace question tokens that closely match catalog *schema* fragments only."""
    out = q
    schema_frags: set[str] = set()
    for _key, sch, _tbl in _table_entries(catalog):
        for p in re.split(r"[_\s]+", (sch or "").lower()):
            if len(p) >= 4 and p not in _STOP_TOKENS:
                schema_frags.add(p)
    for frag in sorted(schema_frags, key=len, reverse=True):
        for tok in list(_question_tokens(out)):
            if tok.lower() == frag or tok.lower() in _STOP_TOKENS:
                continue
            if _token_similarity(tok, frag) >= 0.84:
                out = re.sub(
                    rf"\b{re.escape(tok)}\b",
                    frag,
                    out,
                    count=1,
                    flags=re.IGNORECASE,
                )
                break
    return out


def _schema_signal(question: str, sch: str) -> bool:
    """True when the question clearly refers to this schema (not generic words)."""
    ql = (question or "").lower()
    compact = ql.replace(" ", "_").replace("-", "_")
    sch_l = (sch or "").lower()
    sch_c = sch_l.replace(" ", "_")
    if sch_c and sch_c in compact:
        return True
    frags = [p for p in re.split(r"[_\s]+", sch_l) if p]
    for frag in frags:
        if frag in _STOP_TOKENS:
            continue
        # Require length ≥4 except schema prefixes (GCC → GCC_Hackathon).
        if len(frag) < 3:
            continue
        if len(frag) < 4 and frag != frags[0]:
            continue
        if frag in compact:
            return True
        for tok in _question_tokens(question):
            tl = tok.lower()
            if tl in _STOP_TOKENS:
                continue
            if _token_similarity(tl, frag) >= 0.84:
                return True
            # Acronym prefix: token GCC matches schema GCC_Hackathon.
            if len(tl) >= 3 and sch_c.startswith(tl):
                return True
    return False


_MEASURE_COL_RE = re.compile(r"(amount|total|sum|revenue|price|cost|metric)", re.I)


def _table_has_measure_cols(catalog: Any, sch: str, tbl: str) -> bool:
    try:
        cols = catalog.columns(sch, tbl)
    except Exception:  # noqa: BLE001
        cols = ()
    if not cols:
        key = (sch, tbl)
        raw = getattr(catalog, "tables", None) or {}
        cols = raw.get(key) or raw.get((sch.lower(), tbl.lower())) or ()
    return any(_MEASURE_COL_RE.search(str(c)) for c in cols)


def _expand_from_catalog(q: str, catalog: Any) -> str:
    """
    1) Fuzzy-correct typos against catalog schema fragments.
    2) Append schema/table only when the schema is clearly referenced.
    3) Append one measure column from matched tables when totals are asked.
    """
    out = _rewrite_typos_from_catalog(q, catalog)
    matched: list[tuple[str, str]] = []
    wants_measure = bool(
        re.search(r"\b(total|sum|amount|revenue|price|cost)\b", out, re.I)
    )

    for _key, sch, tbl in _table_entries(catalog):
        if not _schema_signal(out, sch):
            continue
        ql = out.lower()
        compact = ql.replace(" ", "_").replace("-", "_")
        sch_c = sch.lower().replace(" ", "_")
        tbl_c = tbl.lower().replace(" ", "_")
        already_sch = sch_c in compact
        already_tbl = tbl_c in compact
        tbl_mentioned = already_tbl or any(
            tok.lower() == tbl.lower() or _token_similarity(tok, tbl) >= 0.9
            for tok in _question_tokens(out)
            if tok.lower() not in _STOP_TOKENS
        )
        # Cycle 79: never inject a random first schema table (Customer_info)
        # into the question — that poisoned Data Auditor (91ada6780f73).
        # Append table only when user named it, OR question asks for totals and
        # this table actually has measure columns (Orders/Total_Amount path).
        measure_fit = wants_measure and _table_has_measure_cols(catalog, sch, tbl)
        if not tbl_mentioned and not measure_fit:
            if not already_sch:
                # Still surface the schema token for Architect hints.
                out = f"{out} {sch}"
                already_sch = True
            continue
        if (
            not tbl_mentioned
            and measure_fit
            and matched
            and any(
                m[0].lower() == sch.lower() and _table_has_measure_cols(catalog, *m)
                for m in matched
            )
        ):
            # One measure table per schema is enough.
            continue
        if not tbl_mentioned and matched and matched[-1][0].lower() == sch.lower() and not measure_fit:
            continue
        matched.append((sch, tbl))
        pieces: list[str] = []
        if not already_sch:
            pieces.append(sch)
        if not already_tbl and (tbl_mentioned or measure_fit):
            pieces.append(tbl)
        if pieces:
            out = f"{out} {' '.join(pieces)}"

    if wants_measure:
        out = _append_measure_columns(out, catalog, matched)

    return out


def _append_measure_columns(
    q: str,
    catalog: Any,
    matched_keys: list[tuple[str, str]],
) -> str:
    ql = q.lower().replace(" ", "_")
    keys = matched_keys
    if not keys:
        return q
    measure_re = re.compile(r"(amount|total|sum|revenue|price|cost|metric)", re.I)
    for sch, tbl in keys[:8]:
        try:
            cols = catalog.columns(sch, tbl)
        except Exception:  # noqa: BLE001
            continue
        for col in sorted(cols):
            if not measure_re.search(col):
                continue
            if col.lower().replace(" ", "_") in ql:
                continue
            return f"{q} {col}"
    return q

"""Read-only grounding: sample rows + verified entity literals for Sql_Generator."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Callable

from sql_catalog import SqlCatalog, TableRef

# Display/entity columns are detected from live catalog names (no invented fallbacks).
_ENTITY_COL_RE = re.compile(
    r"(name|title|label|sku|description)$",
    re.I,
)
# Categorical / dimension columns — detected by suffix/name pattern only (no table lists).
_CATEGORICAL_COL_RE = re.compile(
    r"(region|category|status|type|country|segment|state|city|department|"
    r"continent|zone|tier|grade|class|industry|market)$",
    re.I,
)
_FetchFn = Callable[[str], Any]


def is_categorical_column(col: str) -> bool:
    return bool(_CATEGORICAL_COL_RE.search(col or ""))


def categorical_columns(catalog: SqlCatalog, ref: TableRef) -> list[str]:
    cols = sorted(catalog.columns(ref.schema, ref.name))
    return [c for c in cols if is_categorical_column(c)]


def probe_columns_for_table(catalog: SqlCatalog, ref: TableRef) -> list[str]:
    """Name/display columns + categorical columns for entity probes."""
    out: list[str] = []
    seen: set[str] = set()
    display = entity_display_column(catalog, ref)
    if display:
        out.append(display)
        seen.add(display.lower())
    for c in categorical_columns(catalog, ref):
        if c.lower() not in seen:
            out.append(c)
            seen.add(c.lower())
    return out


def _soft_plural_stems(text: str) -> list[str]:
    """Light English plural variants for near-match (no domain hardcoding)."""
    t = (text or "").strip().lower()
    if not t:
        return []
    out = [t]
    if t.endswith("ies") and len(t) > 4:
        out.append(t[:-3] + "y")
    if t.endswith("ses") and len(t) > 4:
        out.append(t[:-2])
    if t.endswith("s") and not t.endswith("ss") and len(t) > 3:
        out.append(t[:-1])
    elif not t.endswith("s"):
        out.append(t + "s")
    # Unique preserve order
    seen: set[str] = set()
    uniq: list[str] = []
    for x in out:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


def _fold_entity_text(text: str) -> str:
    """
    Normalize for near-match: drop trademark/punct noise (®™©), collapse spaces.
    Catalog-agnostic — no product/brand lists.
    """
    t = re.sub(r"[®™©]", "", text or "", flags=re.I)
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    return re.sub(r"\s+", " ", t).strip().lower()


def _significant_tokens(text: str) -> list[str]:
    """Alphanumeric tokens from folded entity text (order preserved)."""
    fold = _fold_entity_text(text)
    return [t for t in re.split(r"[^a-z0-9]+", fold) if t and len(t) > 1]


def _last_token_compatible(a: str, b: str) -> bool:
    """
    Cycle 90: multi-word entities must share a compatible *last* token
    (Boots ≠ Gloves) while still allowing Notices↔Notice / Gloves↔Gloves®
    and light last-token typos (Glvoes↔Gloves). Single-token needles fail-open.
    """
    ta = _significant_tokens(a)
    tb = _significant_tokens(b)
    if len(ta) < 2 or len(tb) < 2:
        return True
    la, lb = ta[-1], tb[-1]
    if la == lb:
        return True
    if set(_soft_plural_stems(la)) & set(_soft_plural_stems(lb)):
        return True
    # Typo on the same noun (Glvoes↔Gloves); reject different nouns (Boots↔Gloves).
    return SequenceMatcher(None, la, lb).ratio() >= 0.82


def fuzzy_match_sample(
    user_value: str,
    samples: list[str],
    *,
    threshold: float = 0.78,
) -> str | None:
    """
    Map a user token to the closest catalog sample (case-insensitive).
    Handles Europe/europe, light typos, plural/singular, and trademark punctuation
    (e.g. Gloves ↔ Gloves®) without hardcoding domain values.
    Cycle 90: reject high-ratio near-misses that change the last content token
    (Chemical Resistant Boots ↛ Chemical-Resistant Gloves).
    """
    needle = (user_value or "").strip()
    if not needle or not samples:
        return None
    n_low = needle.lower()
    n_fold = _fold_entity_text(needle)
    for s in samples:
        if str(s).strip().lower() == n_low:
            return str(s).strip()
    # Folded exact (Kevlar Gloves ↔ Kevlar® Gloves) — general punct/TM strip.
    if n_fold:
        for s in samples:
            cand = str(s).strip()
            if cand and _fold_entity_text(cand) == n_fold:
                return cand
    # Soft plural/singular exact against samples (Notice ↔ Notices).
    stems = set(_soft_plural_stems(n_low))
    if n_fold:
        stems |= set(_soft_plural_stems(n_fold))
    for s in samples:
        cand = str(s).strip()
        if not cand:
            continue
        if not _last_token_compatible(needle, cand):
            continue
        c_low = cand.lower()
        if c_low in stems or stems & set(_soft_plural_stems(c_low)):
            return cand
        c_fold = _fold_entity_text(cand)
        if c_fold in stems or stems & set(_soft_plural_stems(c_fold)):
            return cand
    best: str | None = None
    best_score = 0.0
    for s in samples:
        cand = str(s).strip()
        if not cand:
            continue
        if not _last_token_compatible(needle, cand):
            continue
        c_low = cand.lower()
        c_fold = _fold_entity_text(cand)
        score = SequenceMatcher(None, n_low, c_low).ratio()
        if n_fold and c_fold:
            score = max(score, SequenceMatcher(None, n_fold, c_fold).ratio())
        # Also score against plural stems so Notices↔Notice clears threshold.
        for stem in stems:
            score = max(score, SequenceMatcher(None, stem, c_low).ratio())
            if c_fold:
                score = max(score, SequenceMatcher(None, stem, c_fold).ratio())
        if score > best_score:
            best_score = score
            best = cand
    if best is not None and best_score >= float(threshold):
        return best
    return None


def _fetch_distinct_col_values(
    fetch: _FetchFn,
    *,
    table: str,
    col: str,
    max_vals: int = 6,
) -> list[str]:
    col_b = _bracket_ident(col)
    sql = (
        f"SELECT DISTINCT TOP ({int(max_vals)}) {col_b} AS v "
        f"FROM {table} WITH (NOLOCK) "
        f"WHERE {col_b} IS NOT NULL"
    )
    try:
        df = fetch(sql)
    except Exception:  # noqa: BLE001
        return []
    if df is None or getattr(df, "empty", True):
        return []
    vals: list[str] = []
    try:
        for v in df.iloc[:, 0].tolist():
            if v is None:
                continue
            s = str(v).strip()
            if s and s not in vals:
                vals.append(s)
    except Exception:  # noqa: BLE001
        return []
    return vals


def fetch_categorical_samples_for_table(
    catalog: SqlCatalog,
    ref: TableRef,
    *,
    fetch_fn: _FetchFn | None = None,
    max_cols: int = 3,
    max_vals: int = 6,
) -> dict[str, list[str]]:
    """DISTINCT TOP values for categorical columns (read-only)."""
    fetch = _resolve_fetch_fn(fetch_fn)
    if fetch is None:
        return {}
    cols = categorical_columns(catalog, ref)[: max(1, int(max_cols))]
    if not cols:
        return {}
    table = catalog.bracketed(ref.schema, ref.name)
    out: dict[str, list[str]] = {}
    for col in cols:
        vals = _fetch_distinct_col_values(
            fetch, table=table, col=col, max_vals=max_vals
        )
        if vals:
            out[col] = vals
    return out


def fetch_entity_vocab_for_table(
    catalog: SqlCatalog,
    ref: TableRef,
    *,
    fetch_fn: _FetchFn | None = None,
    max_vals: int = 40,
) -> dict[str, list[str]]:
    """
    DISTINCT values from display/name + categorical columns — vocabulary for
    case/typo fuzzy match (any entity type, not just regions).
    """
    fetch = _resolve_fetch_fn(fetch_fn)
    if fetch is None:
        return {}
    cols = probe_columns_for_table(catalog, ref)
    if not cols:
        return {}
    table = catalog.bracketed(ref.schema, ref.name)
    out: dict[str, list[str]] = {}
    for col in cols:
        vals = _fetch_distinct_col_values(
            fetch, table=table, col=col, max_vals=max_vals
        )
        if vals:
            out[col] = vals
    return out


def _resolve_fetch_fn(fetch_fn: _FetchFn | None) -> _FetchFn | None:
    """Use injected fetch, or live ODBC only when SQL_GROUNDING_LIVE_ENABLED."""
    if fetch_fn is not None:
        return fetch_fn
    try:
        from API_unified import SQL_GROUNDING_LIVE_ENABLED

        if not SQL_GROUNDING_LIVE_ENABLED:
            return None
    except Exception:  # noqa: BLE001
        return None
    try:
        # Prefer probe-timed fetch (8s cap) when callers don't inject a fetch.
        from metadata import fetch_dataframe_readonly_probe

        return fetch_dataframe_readonly_probe
    except Exception:  # noqa: BLE001
        try:
            from metadata import fetch_dataframe_readonly

            return fetch_dataframe_readonly
        except Exception:  # noqa: BLE001
            return None


def _n_literal(value: str) -> str:
    return "N'" + str(value).replace("'", "''") + "'"


def _bracket_ident(name: str) -> str:
    return f"[{str(name).replace(']', ']]')}]"


def product_name_column(catalog: SqlCatalog, ref: TableRef) -> str | None:
    """Best string/entity column on this table from catalog names (legacy alias)."""
    return entity_display_column(catalog, ref)


def entity_display_column(catalog: SqlCatalog, ref: TableRef) -> str | None:
    """Pick a display/entity column from the live catalog — never invent a name."""
    cols = sorted(catalog.columns(ref.schema, ref.name))
    # Prefer *name* columns, then other label-like endings.
    ranked: list[tuple[int, str]] = []
    for col in cols:
        if _ENTITY_COL_RE.search(col):
            rank = 0 if re.search(r"name", col, re.I) else 1
            ranked.append((rank, col))
    if not ranked:
        return None
    ranked.sort()
    return ranked[0][1]


def candidate_entity_phrases(question: str) -> list[str]:
    """Extract likely string literals from the question (no product name lists)."""
    try:
        from schema_linker import core_entity_phrases

        core = core_entity_phrases(question)
        if core:
            return core
    except Exception:  # noqa: BLE001
        pass
    try:
        from context_manager import extract_entities

        ents = extract_entities(question)
    except Exception:  # noqa: BLE001
        ents = []
    out: list[str] = []
    seen: set[str] = set()
    for e in ents:
        s = str(e or "").strip()
        if not s or re.fullmatch(r"20\d{2}", s):
            continue
        # Prefer multi-word / Title-ish display names over bare years.
        if len(s.split()) < 2 and not re.search(r"[A-Z]", s):
            continue
        key = s.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def verify_entities_in_table(
    question: str,
    ref: TableRef,
    catalog: SqlCatalog,
    *,
    fetch_fn: _FetchFn | None = None,
    max_entities: int = 3,
) -> list[str]:
    """
    If the question mentions a phrase that exists in a display/entity column
    on this table, return the exact DB string(s) for WHERE clauses.
    """
    col = entity_display_column(catalog, ref)
    if not col:
        return []
    phrases = candidate_entity_phrases(question)[: max(1, int(max_entities))]
    if not phrases:
        return []

    fetch = _resolve_fetch_fn(fetch_fn)
    if fetch is None:
        return []

    table = catalog.bracketed(ref.schema, ref.name)
    col_b = _bracket_ident(col)
    verified: list[str] = []
    for phrase in phrases:
        lit = _n_literal(phrase)
        # Exact first, then case-insensitive equality (SQL Server).
        sql = (
            f"SELECT TOP (1) {col_b} AS entity_value "
            f"FROM {table} WITH (NOLOCK) "
            f"WHERE {col_b} = {lit} OR LOWER({col_b}) = LOWER({lit})"
        )
        try:
            df = fetch(sql)
            if df is None or getattr(df, "empty", True):
                continue
            val = df.iloc[0]["entity_value"]
            if val is None:
                continue
            exact = str(val).strip()
            if exact and exact not in verified:
                verified.append(exact)
        except Exception:  # noqa: BLE001
            continue
    return verified


def fetch_sample_rows(
    ref: TableRef,
    catalog: SqlCatalog,
    *,
    verified_entities: list[str] | None = None,
    fetch_fn: _FetchFn | None = None,
    limit: int = 2,
) -> list[dict[str, Any]]:
    """Fetch 1–2 real rows (preferring verified product entities) for prompt few-shots."""
    fetch = _resolve_fetch_fn(fetch_fn)
    if fetch is None:
        return []

    table = catalog.bracketed(ref.schema, ref.name)
    cols = sorted(catalog.columns(ref.schema, ref.name))
    if not cols:
        return []
    # Keep prompt small: prefer entity/measure/date-ish columns from catalog names.
    preferred = []
    for c in cols:
        low = c.lower()
        if _ENTITY_COL_RE.search(c) or any(
            x in low for x in ("amount", "total", "sum", "date", "time", "count", "qty")
        ):
            preferred.append(c)
    select_cols = preferred[:6] or cols[:6]
    col_sql = ", ".join(_bracket_ident(c) for c in select_cols)
    where = ""
    entity_col = entity_display_column(catalog, ref)
    ents = [e for e in (verified_entities or []) if str(e).strip()]
    if entity_col and ents:
        lits = ", ".join(_n_literal(e) for e in ents[:3])
        where = f" WHERE {_bracket_ident(entity_col)} IN ({lits})"
    sql = f"SELECT TOP ({max(1, min(int(limit), 3))}) {col_sql} FROM {table} WITH (NOLOCK){where}"
    try:
        df = fetch(sql)
        if df is None or getattr(df, "empty", True):
            if where:
                # Fall back to unfiltered samples if entity filter returned nothing.
                return fetch_sample_rows(
                    ref,
                    catalog,
                    verified_entities=None,
                    fetch_fn=fetch,
                    limit=limit,
                )
            return []
        rows: list[dict[str, Any]] = []
        for _, row in df.head(limit).iterrows():
            rows.append({str(k): row[k] for k in df.columns})
        return rows
    except Exception:  # noqa: BLE001
        return []


def format_sample_rows_block(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    lines = ["**Sample rows (use these literal formats; do not invent values):**"]
    for i, row in enumerate(rows, 1):
        parts: list[str] = []
        for k, v in row.items():
            if v is None:
                continue
            if isinstance(v, str):
                parts.append(f"{k} = {_n_literal(v)}")
            else:
                parts.append(f"{k} = {v}")
        if parts:
            lines.append(f"- Row {i}: " + ", ".join(parts))
    return "\n".join(lines) if len(lines) > 1 else ""


def build_table_grounding_block(
    question: str,
    refs: list[TableRef],
    catalog: SqlCatalog,
    *,
    fetch_fn: _FetchFn | None = None,
) -> dict[str, Any]:
    """
    Build grounding payload for the selected table(s):
    selected_table, columns, verified_entities, sample_rows, prompt_block.
    """
    if not refs:
        return {
            "selected_table": "",
            "columns": [],
            "verified_entities": [],
            "sample_rows": [],
            "prompt_block": "",
        }
    primary = refs[0]
    selected = catalog.bracketed(primary.schema, primary.name)
    columns = sorted(catalog.columns(primary.schema, primary.name))
    col_preview = ", ".join(columns[:24])
    if len(columns) > 24:
        col_preview += ", …"
    lines = [
        f"You are querying the table: {selected}. "
        f"Here is the exact schema for this table only. "
        f"The columns are: {col_preview}. "
        "Write the SQL to answer the user's question using ONLY this table.",
    ]
    if len(refs) > 1:
        others = ", ".join(catalog.bracketed(r.schema, r.name) for r in refs[1:])
        lines.append(
            f"Additional linked table(s): {others}. Use provided Foreign Keys only; "
            "do not invent joins."
        )
    # Live entity verify + samples only when fetch is available (injected or live-enabled).
    verified: list[str] = []
    samples: list[dict[str, Any]] = []
    if _resolve_fetch_fn(fetch_fn) is not None:
        verified = verify_entities_in_table(
            question, primary, catalog, fetch_fn=fetch_fn
        )
        samples = fetch_sample_rows(
            primary,
            catalog,
            verified_entities=verified,
            fetch_fn=fetch_fn,
            limit=2,
        )
    else:
        # Offline/unit path: still pass question entities as filter hints (exact casing from Q).
        hints = candidate_entity_phrases(question)
        col = entity_display_column(catalog, primary)
        if hints and col:
            lit_list = ", ".join(_n_literal(v) for v in hints[:3])
            lines.append(
                f"**Entity filter hint:** prefer WHERE {_bracket_ident(col)} IN ({lit_list}) "
                "with N'...' literals (preserve Title Case/spaces)."
            )
    if verified:
        col = entity_display_column(catalog, primary)
        if col:
            lit_list = ", ".join(_n_literal(v) for v in verified)
            lines.append(
                f"**Verified entity filter:** use WHERE {_bracket_ident(col)} IN ({lit_list}) "
                "(exact database strings)."
            )
    sample_block = format_sample_rows_block(samples)
    if sample_block:
        lines.append(sample_block)
    return {
        "selected_table": selected,
        "columns": columns,
        "verified_entities": verified,
        "sample_rows": samples,
        "prompt_block": "\n".join(lines),
    }

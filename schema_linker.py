"""Catalog context for Sql_Generator — full metadata; LLM chooses tables (no Python pick)."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from question_time import date_columns_from_catalog, hint_line, parse_time_window
from sql_catalog import SqlCatalog, TableRef, get_catalog

_FetchFn = Callable[[str], Any]


def _entity_probe_wall_s() -> float:
    try:
        from API_unified import ENTITY_PROBE_WALL_S

        return float(ENTITY_PROBE_WALL_S)
    except Exception:  # noqa: BLE001
        return 2.0


def _entity_probe_retry_wall_s() -> float:
    try:
        from API_unified import ENTITY_PROBE_RETRY_WALL_S

        return float(ENTITY_PROBE_RETRY_WALL_S)
    except Exception:  # noqa: BLE001
        return 4.0


def _entity_probe_total_wall_s() -> float:
    try:
        from API_unified import ENTITY_PROBE_TOTAL_WALL_S

        return float(ENTITY_PROBE_TOTAL_WALL_S)
    except Exception:  # noqa: BLE001
        return 6.0


def _schema_candidate_top_k(default: int = 8) -> int:
    try:
        from API_unified import SCHEMA_CANDIDATE_TOP_K

        return max(2, int(SCHEMA_CANDIDATE_TOP_K))
    except Exception:  # noqa: BLE001
        return max(2, int(default))


def _architect_ungrounded_top_k(default: int = 40) -> int:
    """Ranked catalog size when entity hits are empty (Cycle 75)."""
    try:
        from API_unified import ARCHITECT_UNGBOUNDED_TOP_K

        return max(8, min(120, int(ARCHITECT_UNGBOUNDED_TOP_K)))
    except Exception:  # noqa: BLE001
        return max(8, min(120, int(default)))


def _entity_probe_max_tables(default: int = 6) -> int:
    try:
        from API_unified import ENTITY_PROBE_MAX_TABLES

        return max(1, int(ENTITY_PROBE_MAX_TABLES))
    except Exception:  # noqa: BLE001
        return max(1, int(default))


def _probe_deadline(
    t0: float | None = None, *, wall_s: float | None = None
) -> tuple[float, float]:
    """Return (start, deadline_monotonic) for probe wall."""
    start = time.perf_counter() if t0 is None else float(t0)
    wall = float(_entity_probe_wall_s() if wall_s is None else wall_s)
    return start, start + wall


def _probe_wall_exceeded(deadline: float) -> bool:
    return time.perf_counter() >= float(deadline)

_STOP = frozenset(
    {
        "the",
        "and",
        "use",
        "who",
        "what",
        "how",
        "top",
        "are",
        "for",
        "from",
        "with",
        "last",
        "months",
        "total",
        "amount",
        "spent",
        "does",
        "documentation",
        "about",
        "returns",
        "say",
    }
)


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]+", text or "") if len(t) > 2}


def _table_words_in_question(question: str) -> set[str]:
    q = (question or "").lower()
    words = set(re.findall(r"\b[a-z][a-z0-9_]*\b", q))
    return {w for w in words if len(w) > 2 and w not in _STOP}


def core_entity_phrases(question: str) -> list[str]:
    """Delegate to entity_extractor (no DB verification)."""
    try:
        from entity_extractor import extract_entities

        return [
            e
            for e in extract_entities(question)
            if not re.fullmatch(r"20\d{2}", str(e or "").strip())
        ]
    except Exception:  # noqa: BLE001
        return []


def _is_catalog_noise(catalog: SqlCatalog, sch: str, tbl: str) -> bool:
    """Skip shadow / dbo-encoded duplicates so the LLM cannot pick them."""
    if catalog.is_shadow_table(sch, tbl):
        return True
    if sch.lower() == "dbo" and "." in tbl:
        parts = tbl.split(".", 1)
        if len(parts) == 2 and catalog.has_table(parts[0], parts[1]):
            return True
    return False


def catalog_as_dict(catalog: SqlCatalog) -> dict[str, Any]:
    """Structured catalog for ContextManager.full_catalog."""
    tables: dict[str, Any] = {}
    for sch, tbl in sorted(
        k for k in catalog.tables.keys() if not _is_catalog_noise(catalog, k[0], k[1])
    ):
        br = catalog.bracketed(sch, tbl)
        tables[br] = {
            "schema": sch,
            "table": tbl,
            "columns": sorted(catalog.columns(sch, tbl)),
            "row_count": catalog.approx_row_count(sch, tbl),
        }
    return {"tables": tables, "table_count": len(tables)}


def _catalog_table_line(
    catalog: SqlCatalog,
    sch: str,
    tbl: str,
    *,
    max_cols_per_table: int = 48,
    samples_map: dict[str, dict[str, list[str]]] | None = None,
) -> str:
    br = catalog.bracketed(sch, tbl)
    cols = sorted(catalog.columns(sch, tbl))
    preview = ", ".join(cols[: max(1, int(max_cols_per_table))])
    if len(cols) > max_cols_per_table:
        preview += ", …"
    rows = catalog.approx_row_count(sch, tbl)
    line = f"Table: {br} | Columns: {preview} | Rows: {rows}"
    samp_map = samples_map or {}
    samp = samp_map.get(br) or samp_map.get(br.lower())
    if samp:
        bits = []
        for col, vals in list(samp.items())[:3]:
            shown = ", ".join(repr(v) for v in vals[:5])
            bits.append(f"{col}=[{shown}]")
        if bits:
            line += " | Samples: " + "; ".join(bits)
    return line


def _parse_bracketed_table(name: str) -> tuple[str, str] | None:
    m = re.match(
        r"^\s*\[([^\]]+)\]\s*\.\s*\[([^\]]+)\]\s*$",
        (name or "").strip(),
    )
    if not m:
        return None
    return m.group(1), m.group(2)


def build_catalog_context_for_tables(
    catalog: SqlCatalog,
    tables: list[str],
    *,
    max_cols_per_table: int = 48,
    categorical_samples: dict[str, dict[str, list[str]]] | None = None,
) -> str:
    """
    Catalog lines for a focused bracketed-table list (Cycle 73 prune).
    No hardcoded schema/table names — caller supplies the shortlist.
    """
    lines: list[str] = [
        "**Database Catalog (pruned — focused tables for this question):**",
    ]
    samples_map = categorical_samples or {}
    seen: set[str] = set()
    focus_keys: list[tuple[str, str]] = []
    for raw in tables or []:
        parsed = _parse_bracketed_table(str(raw))
        if not parsed:
            continue
        sch, tbl = catalog.resolve_table_key(parsed[0], parsed[1])
        key = (sch.lower(), tbl.lower())
        if key in seen:
            continue
        if not catalog.has_table(sch, tbl):
            continue
        if _is_catalog_noise(catalog, sch, tbl):
            continue
        seen.add(key)
        focus_keys.append((sch, tbl))
        lines.append(
            _catalog_table_line(
                catalog,
                sch,
                tbl,
                max_cols_per_table=max_cols_per_table,
                samples_map=samples_map,
            )
        )
    if not focus_keys:
        return ""
    # Include FK lines that touch focused tables only.
    fk_all = _all_fk_lines(catalog, limit=48)
    focus_br = {catalog.bracketed(s, t).lower().replace(" ", "") for s, t in focus_keys}
    fk_lines = [
        ln
        for ln in fk_all
        if any(b in ln.lower().replace(" ", "") for b in focus_br)
    ][:16]
    if fk_lines:
        lines.append("")
        lines.append(
            "**Foreign Keys (use these JOINs when multiple tables are needed; "
            "do NOT invent joins):**"
        )
        lines.extend(fk_lines)
    lines.append("")
    lines.append(
        "Rules: prefer tables with Rows > 0 for entity filters; "
        "use exact [schema].[table] names; SELECT/WITH read-only only; "
        "do not invent tables or columns; "
        "match user filter values to Samples case-insensitively "
        "(and prefer the exact Samples spelling in N'...' literals)."
    )
    return "\n".join(lines)


def build_catalog_context(
    catalog: SqlCatalog,
    *,
    max_cols_per_table: int = 48,
    categorical_samples: dict[str, dict[str, list[str]]] | None = None,
) -> str:
    """
    Universal catalog summary for the SQL LLM:
    every non-shadow table → bracketed name, columns, approx row count,
    optional Samples for categorical columns (dynamic, not hardcoded values).
    """
    lines: list[str] = [
        "**Database Catalog (entire schema — pick the right table(s) yourself):**",
    ]
    samples_map = categorical_samples or {}
    keys = sorted(
        k
        for k in catalog.tables.keys()
        if not _is_catalog_noise(catalog, k[0], k[1])
    )
    for sch, tbl in keys:
        lines.append(
            _catalog_table_line(
                catalog,
                sch,
                tbl,
                max_cols_per_table=max_cols_per_table,
                samples_map=samples_map,
            )
        )
    fk_lines = _all_fk_lines(catalog, limit=24)
    if fk_lines:
        lines.append("")
        lines.append(
            "**Foreign Keys (use these JOINs when multiple tables are needed; "
            "do NOT invent joins):**"
        )
        lines.extend(fk_lines)
    lines.append("")
    lines.append(
        "Rules: prefer tables with Rows > 0 for entity filters; "
        "use exact [schema].[table] names; SELECT/WITH read-only only; "
        "do not invent tables or columns; "
        "match user filter values to Samples case-insensitively "
        "(and prefer the exact Samples spelling in N'...' literals)."
    )
    return "\n".join(lines)


def build_catalog_ddl_block(catalog: SqlCatalog) -> str:
    """CREATE TABLE DDL for every non-shadow table (types from live catalog)."""
    lines: list[str] = ["**Exact schema DDL (all tables):**"]
    keys = sorted(
        k
        for k in catalog.tables.keys()
        if not _is_catalog_noise(catalog, k[0], k[1])
    )
    for sch, tbl in keys:
        lines.append(_table_ddl_line(catalog, TableRef(sch, tbl)))
    fk_lines = _all_fk_lines(catalog, limit=24)
    if fk_lines:
        lines.append("")
        lines.append(
            "**Foreign Keys (use these JOINs; do NOT invent joins):**"
        )
        lines.extend(fk_lines)
    return "\n".join(lines)


def _all_fk_lines(catalog: SqlCatalog, *, limit: int = 24) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for edge in catalog.join_edges:
        if edge.parent in catalog.shadow_keys or edge.ref in catalog.shadow_keys:
            continue
        sig = (
            f"{catalog.bracketed(*edge.parent)}.[{edge.parent_column}]="
            f"{catalog.bracketed(*edge.ref)}.[{edge.ref_column}]"
        ).lower()
        if sig in seen:
            continue
        seen.add(sig)
        lines.append(
            f"- JOIN {catalog.bracketed(*edge.parent)} ON "
            f"{catalog.bracketed(*edge.parent)}.[{edge.parent_column}] = "
            f"{catalog.bracketed(*edge.ref)}.[{edge.ref_column}]"
        )
        if len(lines) >= limit:
            break
    return lines


def tables_mentioned_in_question(question: str, catalog: SqlCatalog) -> list[TableRef]:
    """Tables whose catalog name (or schema.name) appears in the question text."""
    from question_sql_normalize import normalize_question_for_sql

    question = normalize_question_for_sql(question)
    q = (question or "").lower()
    q_compact = q.replace(" ", "_").replace("-", "_")
    tw = _table_words_in_question(question)
    found: list[tuple[float, TableRef]] = []
    for key, (sch, tbl) in catalog.display_names.items():
        tl = tbl.lower()
        sl = sch.lower()
        score = 0.0
        if tl in q_compact or tl.replace("_", " ") in q:
            score += 100.0
        if tl in tw:
            score += 60.0
        if sl in tw and tl in tw:
            score += 40.0
        if f"{sl}_{tl}" in q_compact.replace(".", "_"):
            score += 80.0
        if score <= 0:
            continue
        cols = catalog.columns(sch, tbl)
        col_tok = {c.lower() for c in cols}
        score += len(tw & col_tok) * 8
        found.append((score, TableRef(key[0], key[1])))
    found.sort(key=lambda x: x[0], reverse=True)
    return [r for _, r in found]


def _shared_join_columns(catalog: SqlCatalog, key_a: tuple[str, str], key_b: tuple[str, str]) -> list[str]:
    ca = {c.lower(): c for c in catalog.columns(*key_a)}
    cb = {c.lower(): c for c in catalog.columns(*key_b)}
    return sorted({ca[k] for k in ca.keys() & cb.keys()})


def _fk_edges_between(catalog: SqlCatalog, keys: list[tuple[str, str]]) -> list:
    keyset = set(keys)
    return [e for e in catalog.join_edges if e.parent in keyset and e.ref in keyset]


def _join_lines(catalog: SqlCatalog, refs: list[TableRef]) -> list[str]:
    keys = [(r.schema.lower(), r.name.lower()) for r in refs]
    lines: list[str] = []
    seen: set[str] = set()
    fk_edges = _fk_edges_between(catalog, keys)
    for edge in fk_edges:
        sig = (
            f"{catalog.bracketed(*edge.parent)}.[{edge.parent_column}]="
            f"{catalog.bracketed(*edge.ref)}.[{edge.ref_column}]"
        ).lower()
        if sig in seen:
            continue
        seen.add(sig)
        lines.append(
            f"- JOIN {catalog.bracketed(*edge.parent)} ON "
            f"{catalog.bracketed(*edge.parent)}.[{edge.parent_column}] = "
            f"{catalog.bracketed(*edge.ref)}.[{edge.ref_column}]"
        )
    if fk_edges:
        return lines[:12]
    for i, ka in enumerate(keys):
        for kb in keys[i + 1 :]:
            shared = _shared_join_columns(catalog, ka, kb)
            for col in shared:
                if not (
                    col.lower().endswith("_id")
                    or col.lower() == "id"
                    or col.lower().endswith("id")
                ):
                    continue
                left = f"{catalog.bracketed(*ka)}.[{col}]"
                right = f"{catalog.bracketed(*kb)}.[{col}]"
                sig = f"{left}={right}".lower()
                if sig in seen:
                    continue
                seen.add(sig)
                lines.append(f"- JOIN {catalog.bracketed(*kb)} ON {left} = {right}")
    return lines[:12]


def _column_sql_type(catalog: SqlCatalog, ref: TableRef, col: str) -> str:
    typed = catalog.column_type(ref.schema, ref.name, col)
    if typed:
        return typed
    low = (col or "").lower()
    if any(x in low for x in ("date", "time", "timestamp")):
        return "DATETIME"
    if low.endswith("_id") or low == "id":
        return "INT"
    if any(x in low for x in ("amount", "total", "sum", "price", "revenue", "score")):
        return "DECIMAL(18,2)"
    if "count" in low:
        return "INT"
    return "NVARCHAR(255)"


def _table_ddl_line(catalog: SqlCatalog, ref: TableRef) -> str:
    cols = sorted(catalog.columns(ref.schema, ref.name))
    col_specs = ", ".join(f"[{c}] {_column_sql_type(catalog, ref, c)}" for c in cols)
    return f"CREATE TABLE {catalog.bracketed(ref.schema, ref.name)} ({col_specs});"


def _fk_block(catalog: SqlCatalog, refs: list[TableRef]) -> list[str]:
    if len(refs) < 2:
        return _all_fk_lines(catalog, limit=12)
    joins = _join_lines(catalog, refs)
    if not joins:
        return _all_fk_lines(catalog, limit=12)
    return ["**Foreign Keys (use these JOINs; do NOT invent joins):**", *joins]


def _log_catalog_handoff(catalog: SqlCatalog) -> None:
    try:
        from jev_trace import trace_stdout

        n = sum(1 for k in catalog.tables if k not in catalog.shadow_keys)
        trace_stdout(
            f"Schema Linker: Catalog Context → Sql_Generator "
            f"({n} tables; LLM selects tables — no Python score/select)"
        )
    except Exception:  # noqa: BLE001
        pass


@dataclass
class SchemaLinkResult:
    """Compat shim — SQL path no longer pre-selects tables."""

    refs: list[TableRef] = field(default_factory=list)
    scores: dict[tuple[str, str], float] = field(default_factory=dict)
    entity_verified: dict[tuple[str, str], bool] = field(default_factory=dict)
    entity_not_found: bool = False
    entities: list[str] = field(default_factory=list)
    catalog_context: str = ""


def score_table(ref: TableRef, question: str, catalog: SqlCatalog, **_kwargs: Any) -> float:
    """
    Soft name/column overlap only (routing hints). NOT used to pick SQL tables.
    """
    if catalog.is_shadow_table(ref.schema, ref.name):
        return -100.0
    score = 0.0
    tw = _table_words_in_question(question)
    name_toks = _tokens(ref.schema) | _tokens(ref.name)
    if name_toks & tw:
        score += 5.0
    cols = {c.lower() for c in catalog.columns(ref.schema, ref.name)}
    score += float(len(tw & cols))
    rows = catalog.approx_row_count(ref.schema, ref.name)
    if rows > 5:
        score += 2.0
    return score


def score_tables(
    question: str,
    catalog: SqlCatalog,
    **_kwargs: Any,
) -> list[tuple[float, TableRef]]:
    """Soft ranking for dual_route / time-repair hints — not for Sql_Generator selection."""
    from question_sql_normalize import normalize_question_for_sql

    question = normalize_question_for_sql(question)
    scored: list[tuple[float, TableRef]] = []
    for sch, tbl in catalog.tables:
        ref = TableRef(sch, tbl)
        s = score_table(ref, question, catalog)
        if s > 0:
            scored.append((float(s), ref))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored


def top_scored_tables(
    question: str, catalog: SqlCatalog, *, k: int = 2
) -> list[tuple[float, TableRef]]:
    return score_tables(question, catalog)[: max(1, int(k))]


def linked_table_refs(
    question: str,
    *,
    k: int,
    catalog: SqlCatalog | None = None,
    fetch_fn: _FetchFn | None = None,  # noqa: ARG001 — kept for call-site compat
) -> list[TableRef]:
    """Tables named in the question only (LLM owns selection otherwise)."""
    catalog = catalog or get_catalog()
    mentioned = tables_mentioned_in_question(question, catalog)
    return mentioned[: max(1, int(k))] if mentioned else []


def link_schema(
    question: str,
    *,
    k: int = 2,
    catalog: SqlCatalog | None = None,
    fetch_fn: _FetchFn | None = None,  # noqa: ARG001
    verify_cache: dict | None = None,  # noqa: ARG001
) -> SchemaLinkResult:
    catalog = catalog or get_catalog()
    ctx = build_catalog_context(catalog)
    _log_catalog_handoff(catalog)
    return SchemaLinkResult(
        refs=linked_table_refs(question, k=k, catalog=catalog),
        scores={},
        entity_verified={},
        entity_not_found=False,
        entities=core_entity_phrases(question),
        catalog_context=ctx,
    )


def linked_schema_ddl_block(
    question: str,
    *,
    k: int = 2,  # noqa: ARG001 — full catalog always
    catalog: SqlCatalog | None = None,
    fetch_fn: _FetchFn | None = None,  # noqa: ARG001
) -> str:
    catalog = catalog or get_catalog()
    _log_catalog_handoff(catalog)
    return build_catalog_ddl_block(catalog)


def linked_schema_block(
    question: str,
    *,
    k: int = 2,  # noqa: ARG001
    catalog: SqlCatalog | None = None,
    fetch_fn: _FetchFn | None = None,  # noqa: ARG001
) -> str:
    catalog = catalog or get_catalog()
    _log_catalog_handoff(catalog)
    catalog_ctx = build_catalog_context(catalog)
    ddl = build_catalog_ddl_block(catalog)
    lines: list[str] = [
        catalog_ctx,
        "",
        ddl,
        "",
        "**Linked schema (canonical 2-part names only)**:",
    ]
    keys_for_dates: list[tuple[str, str]] = []
    for key in sorted(
        k for k in catalog.tables.keys() if not _is_catalog_noise(catalog, k[0], k[1])
    ):
        sch, tbl = key
        cols = sorted(catalog.columns(sch, tbl))
        col_preview = ", ".join(cols[:20])
        if len(cols) > 20:
            col_preview += ", …"
        lines.append(f"- {catalog.bracketed(sch, tbl)}: {col_preview}")
        keys_for_dates.append((sch, tbl))
    tw = parse_time_window(question)
    if tw:
        dcols = date_columns_from_catalog(question, catalog, keys_for_dates)
        lines.append(hint_line(tw, dcols))
    lines.append(
        "Rules: SELECT/WITH read-only only; use exact bracketed names from the catalog; "
        "no dbo.Schema.Table; use provided Foreign Keys strictly; "
        "LLM chooses table(s) — prefer non-empty row counts."
    )
    return "\n".join(lines)


def _entity_col(catalog: SqlCatalog, sch: str, tbl: str) -> str | None:
    """Live catalog display/entity column — no hardcoded product table lists."""
    try:
        from schema_grounding import entity_display_column

        return entity_display_column(catalog, TableRef(sch, tbl))
    except Exception:  # noqa: BLE001
        return None


def _product_col(catalog: SqlCatalog, sch: str, tbl: str) -> str | None:
    """Back-compat alias for probes."""
    return _entity_col(catalog, sch, tbl)


def _resolve_probe_fetch(fetch_fn: _FetchFn | None) -> _FetchFn | None:
    """Live ODBC when SQL_GROUNDING_LIVE_ENABLED — probe-timed (not 60s SQL timeout)."""
    if fetch_fn is not None:
        return fetch_fn
    try:
        from API_unified import SQL_GROUNDING_LIVE_ENABLED

        if not SQL_GROUNDING_LIVE_ENABLED:
            return None
        from metadata import fetch_dataframe_readonly_probe

        return fetch_dataframe_readonly_probe
    except Exception:  # noqa: BLE001
        return None


def _make_deadline_probe_fetch(deadline: float) -> _FetchFn:
    """Bind wall deadline so each probe query ≤ min(8s, remaining wall)."""

    def _fetch(sql: str):
        from metadata import fetch_dataframe_readonly_probe

        return fetch_dataframe_readonly_probe(sql, deadline=deadline)

    return _fetch


def _probe_unavailable_reason(
    *,
    entities: list[str],
    fetch_ok: bool,
    probe_ok: bool,
    hits: dict[str, list[str]],
) -> str:
    """Structured reason for empty entity-hit hints (Cycle 70 WS4)."""
    ents = [e for e in (entities or []) if str(e).strip()]
    if not ents:
        return "no_entities"
    try:
        from API_unified import ENTITY_EXISTENCE_PROBE_ENABLED, SQL_GROUNDING_LIVE_ENABLED

        if not SQL_GROUNDING_LIVE_ENABLED:
            return "sql_grounding_disabled"
        if not ENTITY_EXISTENCE_PROBE_ENABLED:
            return "existence_probe_disabled"
    except Exception:  # noqa: BLE001
        pass
    if not fetch_ok:
        return "fetch_unavailable"
    if not probe_ok:
        return "probe_error_or_timeout"
    if not hits:
        return "no_hits_in_candidates"
    return "ok"


def _probe_columns(catalog: SqlCatalog, sch: str, tbl: str) -> list[str]:
    try:
        from schema_grounding import probe_columns_for_table

        cols = probe_columns_for_table(catalog, TableRef(sch, tbl))
        if cols:
            return cols
    except Exception:  # noqa: BLE001
        pass
    col = _entity_col(catalog, sch, tbl)
    return [col] if col else []


def build_entity_table_candidates(
    question: str,
    entities: list[str] | None,
    catalog: SqlCatalog | None = None,
    *,
    k: int | None = None,
    exclude: list[str] | None = None,
) -> list[str]:
    """
    Catalog-driven shortlist for Architect when entity hits are empty.
    Ranks by mention / column-token / name-token / row density — no hardcoded names.
    """
    cat = catalog or get_catalog()
    top_k = int(k) if k is not None else _schema_candidate_top_k()
    q_bits = [question or ""]
    for e in entities or []:
        if str(e).strip():
            q_bits.append(str(e).strip())
    ranked_q = " ".join(q_bits)
    exclude_norm = {
        re.sub(r"\s+", "", str(x).lower())
        for x in (exclude or [])
        if str(x).strip()
    }
    out: list[str] = []
    seen: set[str] = set()
    for _score, sch, tbl, _cols in _probe_candidate_tables(
        cat, question=ranked_q, max_tables=max(top_k * 3, 24)
    ):
        if cat.approx_row_count(sch, tbl) <= 0:
            continue
        br = cat.bracketed(sch, tbl)
        key = re.sub(r"\s+", "", br.lower())
        if key in seen or key in exclude_norm:
            continue
        seen.add(key)
        out.append(br)
        if len(out) >= top_k:
            break
    if len(out) < top_k:
        for _sc, ref in score_tables(ranked_q, cat):
            if cat.approx_row_count(ref.schema, ref.name) <= 0:
                continue
            br = cat.bracketed(ref.schema, ref.name)
            key = re.sub(r"\s+", "", br.lower())
            if key in seen or key in exclude_norm:
                continue
            seen.add(key)
            out.append(br)
            if len(out) >= top_k:
                break
    return out


def normalize_bracketed_table(name: str) -> str:
    return re.sub(r"\s+", "", (name or "").lower())


# Linguistic cue families (not table names) — expand question words → column stems.
_METRIC_CUES = frozenset(
    {
        "revenue",
        "amount",
        "total",
        "spent",
        "sales",
        "price",
        "cost",
        "sum",
        "value",
        "highest",
        "combined",
    }
)
_PRODUCT_CUES = frozenset({"product", "item", "sku", "goods", "article"})
_ORDER_CUES = frozenset({"order", "orders", "purchase", "invoice"})
# Catalog column stems for fine/notice/document-type analytics (no table names).
_DOC_FINE_CUES = frozenset(
    {
        "fine",
        "fines",
        "document",
        "notice",
        "notices",
        "penalty",
        "penalties",
        "citation",
    }
)


def question_shape_col_tokens(question: str) -> set[str]:
    """Generic column-stem boosts derived from question wording (catalog-agnostic)."""
    q_toks = _tokens(question or "") | _table_words_in_question(question or "")
    ql = (question or "").lower()
    boost: set[str] = set()
    if q_toks & _METRIC_CUES or any(c in ql for c in _METRIC_CUES):
        boost |= set(_METRIC_CUES)
    if q_toks & _PRODUCT_CUES or any(c in ql for c in _PRODUCT_CUES):
        boost |= set(_PRODUCT_CUES)
    if q_toks & _ORDER_CUES or any(c in ql for c in _ORDER_CUES):
        boost |= set(_ORDER_CUES)
    # Cycle 83/84: domain shape cues → boost matching live column stems into probe top-K.
    if q_toks & _DOC_FINE_CUES or question_wants_document_fine(question):
        boost |= set(_DOC_FINE_CUES)
        boost |= {"type", "amount"}
    if question_wants_expense_ratio(question):
        boost |= {"expense", "ratio", "category", "fund"}
    if question_wants_department_budget(question):
        boost |= {"department", "budget"}
    if question_wants_product_amount(question):
        boost |= set(_PRODUCT_CUES) | set(_METRIC_CUES) | set(_ORDER_CUES)
    return boost


def question_wants_metric_aggregate(question: str) -> bool:
    ql = (question or "").lower()
    if re.search(r"\b(how many|number of|count of)\b", ql):
        return False
    return bool(
        re.search(
            r"\b(revenue|total amount|amount spent|sum of|combined|highest|"
            r"total sales|total revenue)\b",
            ql,
        )
        or (re.search(r"\b(total|sum|amount|revenue|spent)\b", ql) and "count" not in ql)
    )


def question_wants_product_amount(question: str) -> bool:
    """Amount/spend/revenue ask that should prefer name+metric fact tables (catalog cues)."""
    ql = (question or "").lower()
    if re.search(r"\b(amount spent|spent on|total amount|order amount)\b", ql):
        return True
    wants_metric = question_wants_metric_aggregate(question)
    wants_product = bool(
        _tokens(question or "") & _PRODUCT_CUES or re.search(r"\bproduct", ql)
    )
    wants_order = bool(
        re.search(r"\border", ql) and re.search(r"\b(amount|total|revenue|spent)\b", ql)
    )
    return bool(wants_metric and (wants_product or wants_order))


def question_wants_document_fine(question: str) -> bool:
    """
    Fine / document-type / notice asks — empty-repair must not thrash to
    product/price tables (catalog column stems only; no table hardcodes).
    """
    ql = (question or "").lower()
    return bool(
        re.search(
            r"\b(fine|fines|penalty|penalties|document\s*type|document_type|"
            r"late\s+rent|notice|notices)\b",
            ql,
        )
    )


def question_wants_expense_ratio(question: str) -> bool:
    ql = (question or "").lower()
    return bool(
        re.search(r"\b(expense\s*ratio|expenseratio|fund\s+categor)\b", ql)
        or (
            re.search(r"\bexpense", ql)
            and re.search(r"\b(ratio|categor|fund)\b", ql)
        )
    )


def question_wants_department_budget(question: str) -> bool:
    ql = (question or "").lower()
    return bool(
        re.search(r"\bdepartments?\b", ql)
        and re.search(r"\b(budget|largest|biggest)\b", ql)
    )


def question_has_strong_shape(question: str) -> bool:
    """Any question with a catalog-stem shape that must not fall back to shortlist[0]."""
    try:
        from question_shape import question_wants_global_aggregate as _global_agg
    except Exception:  # noqa: BLE001

        def _global_agg(_q: str) -> bool:
            return False

    return bool(
        question_wants_document_fine(question)
        or question_wants_product_amount(question)
        or question_wants_expense_ratio(question)
        or question_wants_department_budget(question)
        or _global_agg(question)
    )


def _global_agg_shape_score(
    question: str, all_cols: set[str], name_l: str
) -> int:
    """
    Score tables for global COUNT/SUM without table-name allowlists.
    Uses question tokens + column stems only.
    """
    ql = (question or "").lower()
    cols = all_cols or set()
    score = 0
    if re.search(r"\border", ql):
        if any(x in name_l for x in ("order", "orders")):
            score += 6
        if any("order" in c for c in cols):
            score += 2
        if any(
            any(s in c for s in ("amount", "total", "product", "item"))
            for c in cols
        ):
            score += 2
    if re.search(r"\bemployee", ql):
        if "employee" in name_l or "employees" in name_l:
            score += 6
        if _cols_hrish(cols):
            score += 4
    if score <= 0:
        # Weak token overlap: question noun appears in table name.
        for tok in _tokens(question or ""):
            if len(tok) >= 4 and tok in name_l:
                score += 2
    return score


def pick_global_agg_canonical_table(
    question: str,
    catalog: SqlCatalog | None = None,
    *,
    existing: list[str] | None = None,
) -> str:
    """
    Cycle 91: deterministic single fact-table for global aggregates.
    Tie-break: higher shape score, then lowercased bracketed name (stable).
    """
    cat = catalog or get_catalog()
    scored: list[tuple[int, str, str]] = []
    seen: set[str] = set()

    def _consider(br: str) -> None:
        parsed = _parse_bracketed_table(br)
        if not parsed:
            return
        sch, tbl = cat.resolve_table_key(parsed[0], parsed[1])
        if not cat.has_table(sch, tbl):
            return
        if _is_catalog_noise(cat, sch, tbl):
            return
        key = normalize_bracketed_table(br)
        if not key or key in seen:
            return
        cols = {str(c).lower() for c in (cat.columns(sch, tbl) or [])}
        name_l = f"{sch} {tbl}".lower()
        sc = _global_agg_shape_score(question, cols, name_l)
        if sc <= 0:
            return
        br_canon = cat.bracketed(sch, tbl)
        seen.add(key)
        scored.append((sc, br_canon.lower(), br_canon))

    for br in list(existing or []):
        _consider(br)
    for sch, tbl in cat.tables:
        _consider(cat.bracketed(sch, tbl))
    if not scored:
        return ""
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored[0][2]


def sql_is_multi_table_aggregate_fanout(sql: str) -> bool:
    """
    True when SQL sums/UNION-aggregates across multiple fact tables
    (live c70e3d4883c9: COUNT(*)+COUNT(*)+… across Orders clones).
    """
    raw = sql or ""
    # Nested COUNT/SUM subselects added together.
    nested = re.findall(
        r"\(\s*SELECT\s+(?:COUNT|SUM|AVG|MIN|MAX)\s*\(",
        raw,
        flags=re.IGNORECASE,
    )
    if len(nested) >= 2:
        return True
    # UNION of aggregates across tables
    if re.search(r"\bUNION\b", raw, re.I) and re.search(
        r"\b(COUNT|SUM|AVG)\s*\(", raw, re.I
    ):
        froms = re.findall(
            r"\bFROM\s+(\[[^\]]+\]\s*\.\s*\[[^\]]+\])",
            raw,
            flags=re.IGNORECASE,
        )
        uniq = {re.sub(r"\s+", "", f).lower() for f in froms}
        if len(uniq) >= 2:
            return True
    return False


def rewrite_global_agg_to_single_table(
    sql: str,
    pinned_table: str,
    question: str,
) -> str | None:
    """
    Collapse fanout SQL to one aggregate on the pinned table.
    COUNT for how-many/number-of; otherwise keep SUM if present else COUNT(*).
    """
    pin = (pinned_table or "").strip()
    if not pin or not _parse_bracketed_table(pin):
        return None
    ql = (question or "").lower()
    wants_count = bool(
        re.search(r"\b(how\s+many|number\s+of|count)\b", ql)
    )
    raw = sql or ""
    if wants_count or not re.search(r"\bSUM\s*\(", raw, re.I):
        return f"SELECT COUNT(*) AS total_count FROM {pin}"
    # Try to reuse a metric column from the fanout SQL.
    m = re.search(
        r"\bSUM\s*\(\s*(\[[^\]]+\](?:\s*\.\s*\[[^\]]+\]){0,2})\s*\)",
        raw,
        re.I,
    )
    if m:
        col = m.group(1)
        # Prefer bare [Col] if qualified.
        parts = re.findall(r"\[([^\]]+)\]", col)
        col_b = f"[{parts[-1]}]" if parts else col
        return f"SELECT SUM({col_b}) AS total_amount FROM {pin}"
    return f"SELECT COUNT(*) AS total_count FROM {pin}"


GLOBAL_AGG_PIN_PROMPT = (
    "Global totals use ONE primary fact table only. "
    "Do NOT sum/UNION COUNT/SUM across multiple similarly named tables "
    "unless the user explicitly asked for across-all / every system."
)


def _cols_document_fineish(all_cols: set[str]) -> bool:
    stems = ("fine", "document", "notice", "penalty", "citation")
    return any(any(s in c for s in stems) for c in all_cols)


def _doc_fine_shape_score(question: str, all_cols: set[str]) -> int:
    """
    Cycle 83: rank fine/document tables — prefer fine* + document*/type*
    over fine_exposure + domain alone (catalog stems only).
    """
    if not all_cols:
        return 0
    ql = (question or "").lower()
    wants_doc_dim = bool(
        re.search(r"\bdocument|notice|notices\b", ql)
        or re.search(r"\bby\s+\w+\s*type\b", ql)
    )
    has_fine = any("fine" in c or "penalty" in c for c in all_cols)
    has_document = any("document" in c for c in all_cols)
    has_notice = any("notice" in c for c in all_cols)
    has_type_dim = any(
        c.endswith("type") or c.endswith("_type") or "document_type" in c
        for c in all_cols
    )
    score = 0
    if has_fine:
        score += 2
    if has_document or has_notice:
        score += 3
    if has_type_dim and wants_doc_dim:
        score += 3
    if has_fine and (has_document or has_notice or has_type_dim):
        score += 4
    return score


def _product_amount_shape_score(all_cols: set[str], name_l: str) -> int:
    """
    Cycle 84: prefer name/product + amount/order fact shapes over
    shelf/daily summaries (catalog stems only — no table-name hardcodes).
    """
    productish = _cols_productish(all_cols)
    has_amount = any(
        any(s in c for s in ("amount", "revenue", "total", "sales", "price", "value", "cost"))
        for c in all_cols
    )
    has_order = "order" in name_l or any("order" in c for c in all_cols)
    # Aggregate/summary grain without line/order context — weaker for "spent on X".
    summaryish = any(
        x in name_l
        for x in ("shelf", "sku_daily", "daily", "summary", "monthly")
    )
    score = 0
    if productish and has_amount:
        score += 5
    if has_order and has_amount:
        score += 5
    if productish and has_order:
        score += 3
    if summaryish and not has_order:
        score -= 3
    if has_amount and not productish and not has_order:
        score -= 1
    return score


def _expense_shape_score(all_cols: set[str]) -> int:
    has_expense = any("expense" in c or "ratio" in c for c in all_cols)
    has_cat = any(
        any(s in c for s in ("category", "categor", "fund", "class"))
        for c in all_cols
    )
    score = 0
    if has_expense:
        score += 4
    if has_cat:
        score += 3
    if has_expense and has_cat:
        score += 4
    return score


def _department_budget_shape_score(all_cols: set[str]) -> int:
    has_dept = any("department" in c for c in all_cols)
    has_budget = any("budget" in c for c in all_cols)
    score = 0
    if has_dept:
        score += 4
    if has_budget:
        score += 4
    if has_dept and has_budget:
        score += 5
    return score


def catalog_shape_score(
    question: str,
    all_cols: set[str],
    *,
    name_l: str = "",
) -> int:
    """Unified shape score for Architect ranking / candidate expand (no table hardcodes)."""
    cols = {str(c).lower() for c in (all_cols or set())}
    nl = (name_l or "").lower()
    if question_wants_document_fine(question):
        return _doc_fine_shape_score(question, cols)
    if question_wants_product_amount(question):
        return _product_amount_shape_score(cols, nl)
    if question_wants_expense_ratio(question):
        return _expense_shape_score(cols)
    if question_wants_department_budget(question):
        return _department_budget_shape_score(cols)
    return 0


def is_identifier_code_column(col: str) -> bool:
    """
    Cycle 85: ID/SKU/code columns must not receive multi-word product-name literals.
    Name/title/label/description columns are never treated as identifiers.
    """
    cl = (col or "").strip().lower().replace(" ", "_")
    if not cl:
        return False
    if any(
        s in cl
        for s in ("name", "title", "label", "description", "product_name", "item_name")
    ):
        return False
    if cl in {"sku", "upc", "ean", "gtin", "barcode"}:
        return True
    if cl.endswith("_id") or cl.endswith("_code") or cl.endswith("_key"):
        return True
    if re.search(r"(^|_)(id|sku|code|key)($|_)", cl):
        return True
    return False


def sql_binds_multiword_entity_to_id_column(sql: str, entity: str) -> bool:
    """True when WHERE ties a multi-word entity literal to an ID/SKU-shaped column."""
    ent = (entity or "").strip()
    if not ent or len(ent.split()) < 2:
        return False
    raw = sql or ""
    # Match [Col] ... = N'entity' / = 'entity' (simple equality filters).
    for m in re.finditer(
        r"\[(?P<col>[^\]]+)\]\s*(?:\)\s*)?=\s*(?:LOWER\s*\(\s*)?N?'(?P<lit>[^']+)'",
        raw,
        re.IGNORECASE,
    ):
        lit = (m.group("lit") or "").strip()
        if lit.lower() != ent.lower() and ent.lower() not in lit.lower():
            continue
        if is_identifier_code_column(m.group("col")):
            return True
    return False


def table_samples_fuzzy_hit(
    bracketed: str,
    entities: list[str],
    samples_map: dict[str, dict[str, list[str]]] | None,
) -> bool:
    """True if any entity fuzzy-matches Samples for this bracketed table."""
    from schema_grounding import fuzzy_match_sample

    cols = (samples_map or {}).get(bracketed) or {}
    vals: list[str] = []
    for vlist in cols.values():
        vals.extend(str(v).strip() for v in (vlist or []) if str(v).strip())
    if not vals:
        # Also try normalized key match.
        needle = normalize_bracketed_table(bracketed)
        for k, cmap in (samples_map or {}).items():
            if normalize_bracketed_table(k) == needle:
                for vlist in (cmap or {}).values():
                    vals.extend(str(v).strip() for v in (vlist or []) if str(v).strip())
                break
    if not vals:
        return False
    for e in entities or []:
        if fuzzy_match_sample(str(e), vals):
            return True
    return False


def prefer_sample_hit_candidate(
    question: str,
    candidates: list[str],
    *,
    entities: list[str] | None = None,
    samples_map: dict[str, dict[str, list[str]]] | None = None,
    catalog: SqlCatalog | None = None,
) -> tuple[str, list[str]]:
    """
    Cycle 85: among shape-fit candidates, prefer those whose Samples hit the entity.
    Falls back to pick_shape_aware_candidate.
    """
    cands = [c for c in (candidates or []) if str(c).strip()]
    if not cands:
        return "", []
    ents = [str(e).strip() for e in (entities or []) if str(e).strip()]
    hit_first: list[str] = []
    rest: list[str] = []
    for br in cands:
        if ents and table_samples_fuzzy_hit(br, ents, samples_map):
            hit_first.append(br)
        else:
            rest.append(br)
    ordered = hit_first + rest if hit_first else cands
    prefer, cols = pick_shape_aware_candidate(question, ordered, catalog=catalog)
    if prefer and hit_first:
        # If shape pick ignored a sample-hit table, promote first hit that still shape-fits.
        prefer2, cols2 = pick_shape_aware_candidate(
            question, hit_first, catalog=catalog
        )
        if prefer2:
            return prefer2, cols2
    return prefer, cols


def prefetch_candidate_samples(
    candidates: list[str],
    catalog: SqlCatalog | None = None,
    *,
    samples_map: dict[str, dict[str, list[str]]] | None = None,
    max_tables: int = 4,
) -> dict[str, dict[str, list[str]]]:
    """
    Cycle 85: pull DISTINCT vocab for top remaining candidates so sample-hit
    prefer can see entity spelling (® fold) before alt-table thrash.
    """
    from schema_grounding import fetch_entity_vocab_for_table
    from sql_catalog import TableRef

    cat = catalog or get_catalog()
    out: dict[str, dict[str, list[str]]] = dict(samples_map or {})
    n = 0
    for br in candidates or []:
        if n >= max(1, int(max_tables)):
            break
        key = str(br or "").strip()
        if not key:
            continue
        # Skip if we already have non-empty vocab for this table.
        existing = out.get(key) or {}
        if any(existing.values()):
            continue
        parsed = _parse_bracketed_table(key)
        if not parsed:
            continue
        sch, tbl = cat.resolve_table_key(parsed[0], parsed[1])
        if not cat.has_table(sch, tbl):
            continue
        vocab = fetch_entity_vocab_for_table(
            cat, TableRef(sch, tbl), max_vals=40
        )
        n += 1
        if vocab:
            out[key] = vocab
    return out


def rewrite_sql_bracketed_table(sql: str, old_br: str, new_br: str) -> str:
    """
    Cycle 86: retarget every [schema].[table] occurrence of old_br to new_br
    (FROM + fully-qualified SELECT/WHERE columns). Case-insensitive; flexible
    whitespace around the dot. No hardcoding of table names.
    """
    raw = sql or ""
    old = (old_br or "").strip()
    new = (new_br or "").strip()
    if not raw or not old or not new:
        return raw
    parsed = _parse_bracketed_table(old)
    if not parsed:
        return raw
    sch, tbl = parsed
    pat = re.compile(
        rf"\[{re.escape(sch)}\]\s*\.\s*\[{re.escape(tbl)}\]",
        re.IGNORECASE,
    )
    out = pat.sub(new, raw)
    # Also catch FROM when old_br was only known via failed_table but SQL used
    # a differently-cased / spaced form already covered by pat above.
    return out


def _first_from_bracketed_table(sql: str) -> str:
    m = re.search(
        r"(?is)\bFROM\s+(\[[^\]]+\]\s*\.\s*\[[^\]]+\])",
        sql or "",
    )
    if not m:
        return ""
    return re.sub(r"\s+", "", m.group(1))


def try_rebind_sql_to_sample_hit(
    sql: str,
    *,
    entities: list[str],
    samples_map: dict[str, dict[str, list[str]]] | None,
    candidates: list[str],
    catalog: SqlCatalog | None = None,
    failed_table: str = "",
) -> tuple[str, list[tuple[str, str]]] | None:
    """
    Deterministic same-SQL rebind: switch ALL [schema].[table] quals + N'literal'
    to a candidate whose Samples fuzzy-match the entity. No LLM.
    Returns (new_sql, corrections).
    """
    from schema_grounding import fuzzy_match_sample
    from question_clarify import rewrite_sql_literals_with_corrections

    raw = (sql or "").strip()
    ents = [str(e).strip() for e in (entities or []) if str(e).strip()]
    if not raw or not ents:
        return None
    cat = catalog or get_catalog()
    failed_n = normalize_bracketed_table(failed_table)
    from_br = _first_from_bracketed_table(raw)
    # Prefer explicit failed_table; fall back to FROM clause in SQL.
    old_br = (failed_table or "").strip() or from_br
    for br in candidates or []:
        if normalize_bracketed_table(br) == failed_n:
            continue
        if not table_samples_fuzzy_hit(br, ents, samples_map):
            continue
        # Collect corrections from this table's samples.
        cols = (samples_map or {}).get(br) or {}
        if not cols:
            # Normalized-key fallback for samples_map keys.
            needle = normalize_bracketed_table(br)
            for k, cmap in (samples_map or {}).items():
                if normalize_bracketed_table(k) == needle:
                    cols = cmap or {}
                    break
        vals: list[str] = []
        for vlist in cols.values():
            vals.extend(str(v).strip() for v in (vlist or []) if str(v).strip())
        if not vals:
            continue
        corr: list[tuple[str, str]] = []
        for e in ents:
            matched = fuzzy_match_sample(e, vals)
            if matched and matched != e:
                corr.append((e, matched))
            elif matched:
                # Exact fold match may equal after strip — still use catalog spelling.
                if matched != e:
                    corr.append((e, matched))
        # Also fix SQL literals via fuzzy even if entity list spelling differs.
        from question_clarify import corrections_from_sql_literals

        for a, b in corrections_from_sql_literals(raw, {br: cols}):
            if not any(str(x[0]).lower() == str(a).lower() for x in corr):
                corr.append((a, b))
        parsed = _parse_bracketed_table(br)
        if not parsed:
            continue
        sch, tbl = cat.resolve_table_key(parsed[0], parsed[1])
        new_br = cat.bracketed(sch, tbl)
        # Cycle 86: rewrite every qualified ref of the failed/FROM table, not
        # only the FROM clause (live 4104 on leftover [old].[col] after FROM swap).
        new_sql = rewrite_sql_bracketed_table(raw, old_br, new_br)
        if from_br and normalize_bracketed_table(from_br) != normalize_bracketed_table(
            old_br
        ):
            new_sql = rewrite_sql_bracketed_table(new_sql, from_br, new_br)
        # Ensure FROM points at target even if old_br parse missed a variant.
        new_sql = re.sub(
            r"(?is)(\bFROM\s+)(\[[^\]]+\]\s*\.\s*\[[^\]]+\])",
            rf"\1{new_br}",
            new_sql,
            count=1,
        )
        if corr:
            new_sql = rewrite_sql_literals_with_corrections(new_sql, corr)
        if new_sql.strip() == raw.strip() and not corr:
            if normalize_bracketed_table(new_br) == failed_n:
                continue
        if new_sql.strip() and new_sql.strip() != raw.strip():
            return new_sql, corr or [(ents[0], ents[0])]
    return None


def expand_shape_candidates_from_catalog(
    question: str,
    catalog: SqlCatalog | None = None,
    *,
    existing: list[str] | None = None,
    k: int = 8,
) -> list[str]:
    """
    Cycle 84: when probe shortlist lacks shape-fit tables, pull top catalog
    tables by column-stem shape score (generalized — any domain).
    """
    if not question_has_strong_shape(question):
        return list(existing or [])
    cat = catalog or get_catalog()
    scored: list[tuple[int, str]] = []
    for sch, tbl in cat.tables:
        if _is_catalog_noise(cat, sch, tbl):
            continue
        cols = {str(c).lower() for c in (cat.columns(sch, tbl) or [])}
        if not cols:
            continue
        name_l = f"{sch} {tbl}".lower()
        sc = catalog_shape_score(question, cols, name_l=name_l)
        if sc <= 0:
            continue
        scored.append((sc, cat.bracketed(sch, tbl)))
    scored.sort(key=lambda x: x[0], reverse=True)
    out: list[str] = []
    seen: set[str] = set()
    for br in list(existing or []):
        key = normalize_bracketed_table(br)
        if key and key not in seen:
            seen.add(key)
            out.append(br)
    for _sc, br in scored[: max(1, int(k))]:
        key = normalize_bracketed_table(br)
        if key and key not in seen:
            seen.add(key)
            out.append(br)
        if len(out) >= max(1, int(k)) + len(existing or []):
            break
    return out


def _table_metric_columns(catalog: SqlCatalog, sch: str, tbl: str) -> list[str]:
    cols = list(catalog.columns(sch, tbl) or [])
    out: list[str] = []
    for c in cols:
        cl = str(c).lower()
        if any(
            stem in cl
            for stem in (
                "amount",
                "revenue",
                "total",
                "sales",
                "price",
                "cost",
                "value",
                "fine",
                "expense",
                "ratio",
                "penalty",
            )
        ):
            out.append(str(c))
    return out


def _cols_productish(all_cols: set[str]) -> bool:
    return any(
        any(p in c for p in ("product", "item", "sku", "name")) for c in all_cols
    )


def _cols_hrish(all_cols: set[str]) -> bool:
    """
    HR/leave/employee-profile shape via column stems only (no table-name hardcodes).
    Used to skip Dummy/leave tables for product-amount empty-repair.
    """
    stems = (
        "leave",
        "employee",
        "gender",
        "salary",
        "wage",
        "vacation",
        "rel exp",
        "rel_exp",
        "relexp",
        "hire",
        "termination",
        "headcount",
    )
    for c in all_cols:
        cl = c.replace("_", " ")
        if any(s in cl for s in stems):
            return True
    return False


def pick_shape_aware_candidate(
    question: str,
    candidates: list[str],
    catalog: SqlCatalog | None = None,
) -> tuple[str, list[str]]:
    """
    Prefer candidates whose columns fit question shape (metric/product/fine/…).
    Cycle 84: NEVER return candidates[0] when shape filters reject all, or when
    the question has a strong shape cue — callers must expand catalog / unground.
    """
    cands = [c for c in (candidates or []) if str(c).strip()]
    if not cands:
        return "", []
    cat = catalog or get_catalog()
    wants_metric = question_wants_metric_aggregate(question)
    ql = (question or "").lower()
    wants_product = bool(
        _tokens(question or "") & _PRODUCT_CUES
        or re.search(r"\bproduct", ql)
    )
    wants_order_amount = bool(
        re.search(r"\border", ql) and re.search(r"\b(amount|total|revenue|spent)\b", ql)
    )
    wants_spend = question_wants_product_amount(question)
    wants_doc_fine = question_wants_document_fine(question)
    wants_expense = question_wants_expense_ratio(question)
    wants_dept = question_wants_department_budget(question)
    strong = question_has_strong_shape(question)
    # Ranked by unified shape score (higher first).
    ranked: list[tuple[int, str, list[str]]] = []
    rejected = 0
    for br in cands:
        parsed = _parse_bracketed_table(br)
        if not parsed:
            continue
        sch, tbl = cat.resolve_table_key(parsed[0], parsed[1])
        if not cat.has_table(sch, tbl):
            continue
        metric_cols = _table_metric_columns(cat, sch, tbl)
        all_cols = {c.lower() for c in (cat.columns(sch, tbl) or [])}
        name_l = f"{sch} {tbl}".lower()
        paymentish = any(
            x in name_l for x in ("payment", "refund", "invoice", "payout")
        )
        productish = _cols_productish(all_cols)
        hrish = _cols_hrish(all_cols)
        doc_fineish = _cols_document_fineish(all_cols)
        if wants_doc_fine and not doc_fineish:
            rejected += 1
            continue
        if wants_expense and _expense_shape_score(all_cols) <= 0:
            rejected += 1
            continue
        if wants_dept and _department_budget_shape_score(all_cols) <= 0:
            rejected += 1
            continue
        if wants_metric and not metric_cols:
            rejected += 1
            continue
        if wants_product and not productish and not metric_cols:
            rejected += 1
            continue
        if (wants_product or wants_order_amount or wants_spend) and paymentish and not productish:
            rejected += 1
            continue
        if (wants_product or wants_order_amount or wants_spend) and hrish and not productish:
            rejected += 1
            continue
        if wants_spend and _product_amount_shape_score(all_cols, name_l) <= 0:
            rejected += 1
            continue
        sc = catalog_shape_score(question, all_cols, name_l=name_l)
        if strong and sc <= 0 and not (wants_metric and metric_cols and not strong):
            # Strong-shape question but this table scores 0 — skip.
            if wants_doc_fine or wants_expense or wants_dept or wants_spend:
                rejected += 1
                continue
        ranked.append((sc, cat.bracketed(sch, tbl), metric_cols))
    if ranked:
        ranked.sort(key=lambda x: x[0], reverse=True)
        _sc, br, mcols = ranked[0]
        return br, mcols
    # Cycle 84: empty when rejected or strong shape — never force shortlist[0].
    if rejected or strong:
        return "", []
    return cands[0], []


def table_in_allowlist(selected: str, allowlist: list[str] | None) -> bool:
    """True if selected is empty (unknown) or matches an allowlist entry."""
    cands = [c for c in (allowlist or []) if str(c).strip()]
    if not cands:
        return True
    needle = normalize_bracketed_table(selected)
    if not needle:
        return False
    return any(normalize_bracketed_table(c) == needle or needle in normalize_bracketed_table(c) or normalize_bracketed_table(c) in needle for c in cands)


def _probe_candidate_tables(
    catalog: SqlCatalog,
    *,
    question: str = "",
    max_tables: int = 24,
) -> list[tuple[int, str, str, list[str]]]:
    """
    Rank tables that have display and/or categorical probe columns.
    Prefer question-mentioned names, table/column token overlap, then denser tables.
    Never hardcode schema/table names.
    """
    q_tokens = _table_words_in_question(question)
    # Include entity-like phrases so "fine amount" / filter nouns boost columns.
    q_tokens |= _tokens(question or "")
    shape_toks = question_shape_col_tokens(question)
    q_tokens |= shape_toks
    mentioned = {r.key() for r in tables_mentioned_in_question(question, catalog)}
    cands: list[tuple[int, str, str, list[str]]] = []
    for sch, tbl in catalog.tables:
        if _is_catalog_noise(catalog, sch, tbl):
            continue
        cols = _probe_columns(catalog, sch, tbl)
        all_cols = list(catalog.columns(sch, tbl) or [])
        if not cols and not all_cols:
            continue
        # Prefer real probe cols; stringish-only fallback (avoid bigint ids → ODBC 8114).
        if cols:
            probe_cols = cols
        else:
            probe_cols = _stringish_probe_columns(
                catalog, sch, tbl, [str(c) for c in all_cols[:8]]
            )[:3]
        rows = catalog.approx_row_count(sch, tbl)
        boost = 0
        if (sch.lower(), tbl.lower()) in mentioned:
            boost += 5_000_000
        # Token overlap on table name (e.g. "order" ↔ Orders / "client" ↔ clients).
        name_tokens = _tokens(f"{sch} {tbl}")
        # Also split schema pieces so brand↔schema fuzzy tokens can overlap.
        name_tokens |= {p for p in re.split(r"[_\W]+", f"{sch}_{tbl}".lower()) if len(p) > 2}
        overlap = len(name_tokens & q_tokens)
        if overlap:
            boost += 100_000 * overlap
        # Soft brand / schema near-match (Dupont↔dupoint) via substring.
        for qt in list(q_tokens):
            if len(qt) < 4:
                continue
            for nt in name_tokens:
                if len(nt) < 4:
                    continue
                if qt in nt or nt in qt:
                    boost += 80_000
                    break
        # Column-name overlap (e.g. "fine" ↔ fine_amount) — beats pure row-count.
        col_tokens: set[str] = set()
        for c in all_cols:
            col_tokens |= _tokens(c)
            # Split snake/camel pieces already via _tokens; also raw lower token.
            cl = str(c).lower()
            if len(cl) > 2:
                col_tokens.add(cl)
        col_overlap = len(col_tokens & q_tokens)
        if col_overlap:
            boost += 250_000 * col_overlap
        # Cycle 74: shape-column boost (revenue/amount/product stems ∩ live columns).
        shape_hits = len(col_tokens & shape_toks) if shape_toks else 0
        if shape_hits:
            boost += 300_000 * shape_hits
        # Cycle 78: product+amount recall — tables with name-like AND amount-like cols
        # rise above HR/payment when question has spend/revenue cues (no table hardcodes).
        all_cols_l = {str(c).lower() for c in all_cols}
        productish = _cols_productish(all_cols_l)
        metricish = bool(_table_metric_columns(catalog, sch, tbl))
        if (
            productish
            and metricish
            and (shape_toks & _METRIC_CUES or question_wants_product_amount(question))
        ):
            boost += 550_000
        # Cycle 83/84: strong shape scores lift matching tables into probe top-K.
        name_l = f"{sch} {tbl}".lower()
        shape_sc = catalog_shape_score(question, all_cols_l, name_l=name_l)
        if shape_sc > 0 and question_has_strong_shape(question):
            boost += 100_000 * shape_sc
        if rows <= 0 and boost == 0:
            continue
        # Prefer stringish probe cols; never fall back to numeric id columns (8114).
        safe_probe = _stringish_probe_columns(catalog, sch, tbl, probe_cols)
        if not safe_probe and not cols:
            continue
        score = boost + min(int(rows), 50_000)
        cands.append((score, sch, tbl, safe_probe or probe_cols))
    cands.sort(key=lambda x: x[0], reverse=True)
    return cands[: max(1, int(max_tables))]


_STRING_TYPE_RE = re.compile(
    r"char|text|nchar|nvarchar|varchar|sysname|uniqueidentifier|xml", re.I
)
_NUMERIC_TYPE_RE = re.compile(
    r"\b(int|bigint|smallint|tinyint|decimal|numeric|float|real|money|smallmoney|bit)\b",
    re.I,
)


def _is_stringish_column(catalog: SqlCatalog, sch: str, tbl: str, col: str) -> bool:
    """True unless catalog type is clearly numeric (skip bigint probes → ODBC 8114)."""
    try:
        ctype = catalog.column_type(sch, tbl, col)
    except Exception:  # noqa: BLE001
        ctype = None
    if not ctype:
        return True
    if _NUMERIC_TYPE_RE.search(str(ctype)) and not _STRING_TYPE_RE.search(str(ctype)):
        return False
    return True


def _stringish_probe_columns(
    catalog: SqlCatalog, sch: str, tbl: str, cols: list[str]
) -> list[str]:
    return [c for c in (cols or []) if _is_stringish_column(catalog, sch, tbl, c)]


def _is_probe_conversion_error(exc: BaseException) -> bool:
    s = str(exc).lower()
    return bool(
        "8114" in s
        or "converting data type" in s
        or "nvarchar to bigint" in s
        or "nvarchar to int" in s
        or "nvarchar to decimal" in s
    )


def _entity_exists_in_table(
    fetch: _FetchFn,
    *,
    table: str,
    col: str,
    ent: str,
) -> bool:
    col_b = f"[{col.replace(']', ']]')}]"
    raw_ent = str(ent or "")
    lit = "N'" + raw_ent.replace("'", "''") + "'"
    like = (
        "N'%"
        + raw_ent.replace("'", "''").replace("%", "[%]").replace("_", "[_]")
        + "%'"
    )
    # Cycle 81: punct/TM fold (Chemical-Resistant ↔ Chemical Resistant, Kevlar®).
    # Catalog-agnostic REPLACE chain — no product hardcoding.
    fold_col = (
        f"LOWER(REPLACE(REPLACE(REPLACE(REPLACE("
        f"CAST({col_b} AS NVARCHAR(4000)), N'-', N' '), N'®', N''), "
        f"N'™', N''), N'  ', N' '))"
    )
    fold_lit = (
        "LOWER(REPLACE(REPLACE(REPLACE(REPLACE("
        f"{lit}, N'-', N' '), N'®', N''), N'™', N''), N'  ', N' '))"
    )
    sql = (
        f"SELECT TOP 1 1 AS ok FROM {table} WITH (NOLOCK) "
        f"WHERE {col_b} = {lit} OR LOWER({col_b}) = LOWER({lit}) "
        f"OR {col_b} LIKE {like} "
        f"OR {fold_col} = {fold_lit}"
    )
    try:
        df = fetch(sql)
        return df is not None and not getattr(df, "empty", True)
    except Exception as exc:  # noqa: BLE001
        # Cycle 78: cast/type mismatch — skip col (optional NVARCHAR retry), don't poison pass.
        if not _is_probe_conversion_error(exc):
            return False
        try:
            from jev_trace import trace_stdout

            trace_stdout(f"Entity probe cast-skip {table}.{col}")
        except Exception:  # noqa: BLE001
            pass
        cast_sql = (
            f"SELECT TOP 1 1 AS ok FROM {table} WITH (NOLOCK) "
            f"WHERE CAST({col_b} AS NVARCHAR(4000)) = {lit} "
            f"OR LOWER(CAST({col_b} AS NVARCHAR(4000))) = LOWER({lit}) "
            f"OR CAST({col_b} AS NVARCHAR(4000)) LIKE {like}"
        )
        try:
            df = fetch(cast_sql)
            return df is not None and not getattr(df, "empty", True)
        except Exception:  # noqa: BLE001
            return False


def collect_entity_hits(
    entities: list[str],
    catalog: SqlCatalog,
    *,
    fetch_fn: _FetchFn | None = None,
    max_tables: int | None = None,
    question: str = "",
    max_tables_per_entity: int = 4,
    deadline: float | None = None,
) -> tuple[dict[str, list[str]], bool]:
    """
    Map each entity → bracketed tables where a read-only probe found it.
    Returns (hits, probe_attempted_ok). Empty hits + False → fail-open.
    Stops early when ENTITY_PROBE_WALL_S is exceeded (fail-open with partial hits).
    """
    ents = [
        e
        for e in (entities or [])
        if str(e).strip() and not re.fullmatch(r"20\d{2}", str(e).strip())
    ]
    if not ents:
        return {}, True
    # Injected fetch_fn (tests / callers) always allowed; else respect env flag.
    if fetch_fn is None:
        try:
            from API_unified import ENTITY_EXISTENCE_PROBE_ENABLED

            if not ENTITY_EXISTENCE_PROBE_ENABLED:
                return {}, False
        except Exception:  # noqa: BLE001
            pass
    fetch = _resolve_probe_fetch(fetch_fn)
    if fetch is None:
        return {}, False
    n_tables = int(max_tables) if max_tables is not None else _entity_probe_max_tables(6)
    if deadline is None:
        _, deadline = _probe_deadline()
    cands = _probe_candidate_tables(
        catalog, question=question, max_tables=n_tables
    )
    if not cands:
        return {}, False
    hits: dict[str, list[str]] = {}
    probe_ok = False
    for ent in ents:
        if _probe_wall_exceeded(deadline):
            break
        found_tables: list[str] = []
        for _score, sch, tbl, cols in cands:
            if _probe_wall_exceeded(deadline):
                break
            br = catalog.bracketed(sch, tbl)
            hit_here = False
            for col in cols:
                if _probe_wall_exceeded(deadline):
                    break
                if _entity_exists_in_table(fetch, table=br, col=col, ent=ent):
                    probe_ok = True
                    hit_here = True
                    break
                # Still counts as a successful probe attempt if query ran.
                probe_ok = True
            if hit_here:
                found_tables.append(br)
                if len(found_tables) >= max(1, int(max_tables_per_entity)):
                    break
        if found_tables:
            hits[ent] = found_tables
    return hits, probe_ok


def format_entity_hit_block(hits: dict[str, list[str]], entities: list[str]) -> str:
    """Prompt block: which tables contain which extracted strings (dynamic)."""
    ents = [
        e
        for e in (entities or [])
        if str(e).strip() and not re.fullmatch(r"20\d{2}", str(e).strip())
    ]
    if not ents:
        return "(no extracted entities)"
    if not hits:
        return (
            "(no live entity hits — probe unavailable or no matches; "
            "use catalog row counts and column names carefully)"
        )
    lines: list[str] = []
    for ent in ents:
        tables = hits.get(ent) or []
        if tables:
            lines.append(f'- "{ent}" found in: {", ".join(tables)}')
        else:
            lines.append(f'- "{ent}" found in: (no hits)')
    return "\n".join(lines)


def collect_categorical_samples(
    catalog: SqlCatalog,
    *,
    fetch_fn: _FetchFn | None = None,
    question: str = "",
    max_tables: int | None = None,
    deadline: float | None = None,
) -> dict[str, dict[str, list[str]]]:
    """
    Bracketed table → {col: [sample values]} for categorical columns.
    Prefer question-overlapping / denser tables. No hardcoded table names.
    Respects ENTITY_PROBE_WALL_S (fail-open / partial).
    """
    from schema_grounding import fetch_categorical_samples_for_table

    n_tables = int(max_tables) if max_tables is not None else _entity_probe_max_tables(6)
    if deadline is None:
        _, deadline = _probe_deadline()
    cands = _probe_candidate_tables(
        catalog, question=question, max_tables=n_tables
    )
    out: dict[str, dict[str, list[str]]] = {}
    for _score, sch, tbl, _cols in cands:
        if _probe_wall_exceeded(deadline):
            break
        ref = TableRef(sch, tbl)
        samp = fetch_categorical_samples_for_table(
            catalog, ref, fetch_fn=fetch_fn
        )
        if samp:
            out[catalog.bracketed(sch, tbl)] = samp
    return out


def resolve_entities_to_catalog_spelling(
    entities: list[str],
    samples_map: dict[str, dict[str, list[str]]],
) -> tuple[list[str], list[tuple[str, str]]]:
    """
    Case/typo-tolerant map onto live vocabulary (any column Samples).
    Returns (resolved_entities, corrections[(original, canonical)]).
    """
    from schema_grounding import fuzzy_match_sample

    all_vals: list[str] = []
    for cols in (samples_map or {}).values():
        for vals in cols.values():
            all_vals.extend(vals)
    if not all_vals:
        return list(entities or []), []
    resolved: list[str] = []
    corrections: list[tuple[str, str]] = []
    seen: set[str] = set()
    for e in entities or []:
        s = str(e or "").strip()
        if not s:
            continue
        matched = fuzzy_match_sample(s, all_vals)
        use = matched or s
        if use != s:
            corrections.append((s, use))
        key = use.lower()
        if key in seen:
            continue
        seen.add(key)
        resolved.append(use)
    return resolved, corrections


def collect_entity_vocab_samples(
    catalog: SqlCatalog,
    *,
    fetch_fn: _FetchFn | None = None,
    question: str = "",
    max_tables: int | None = None,
    deadline: float | None = None,
) -> dict[str, dict[str, list[str]]]:
    """Name + categorical DISTINCT vocab for fuzzy entity resolution (general)."""
    from schema_grounding import fetch_entity_vocab_for_table

    n_tables = int(max_tables) if max_tables is not None else _entity_probe_max_tables(6)
    if deadline is None:
        _, deadline = _probe_deadline()
    cands = _probe_candidate_tables(
        catalog, question=question, max_tables=n_tables
    )
    out: dict[str, dict[str, list[str]]] = {}
    for _score, sch, tbl, _cols in cands:
        if _probe_wall_exceeded(deadline):
            break
        ref = TableRef(sch, tbl)
        samp = fetch_entity_vocab_for_table(
            catalog, ref, fetch_fn=fetch_fn
        )
        if samp:
            out[catalog.bracketed(sch, tbl)] = samp
    return out


_PROPER_NOUN_RE = re.compile(r"\b([A-Z][a-zA-Z0-9]{2,})\b")

try:
    from english_fillers import ENGLISH_FUNCTION_WORDS as _ENGLISH_FUNCTION_WORDS
except Exception:  # noqa: BLE001
    _ENGLISH_FUNCTION_WORDS = frozenset()

_SOFT_BRAND_SKIP = frozenset(
    {
        "which",
        "what",
        "when",
        "where",
        "whose",
        "whom",
        "how",
        "why",
        "the",
        "and",
        "for",
        "from",
        "with",
        "this",
        "that",
        "these",
        "those",
        "please",
        "thanks",
        "generated",
        "highest",
        "total",
        "combined",
        "based",
        # Cycle 79: lowercase catalog scan must not treat common nouns as brands.
        "product",
        "products",
        "order",
        "orders",
        "customer",
        "customers",
        "client",
        "clients",
        "revenue",
        "amount",
        "category",
        "categories",
        "average",
        "rating",
        "ratings",
        "employee",
        "employees",
        "schema",
        "table",
        "tables",
        "select",
        "count",
        "number",
    }
) | frozenset(_ENGLISH_FUNCTION_WORDS)


def extract_soft_brand_entities(
    question: str,
    catalog: SqlCatalog,
    *,
    samples_map: dict[str, dict[str, list[str]]] | None = None,
    existing: list[str] | None = None,
) -> list[str]:
    """
    Catalog-driven single-token ProperNouns (brands/orgs/schemas).
    Keep token only if it fuzzy/substring-matches schema, table, or Samples.
    """
    q = question or ""
    have = {str(e).strip().lower() for e in (existing or []) if str(e).strip()}
    id_strings: list[str] = []
    raw_tables = getattr(catalog, "tables", None) or {}
    keys_iter = raw_tables.keys() if hasattr(raw_tables, "keys") else raw_tables
    for item in keys_iter:
        if not (isinstance(item, tuple) and len(item) == 2):
            continue
        sch, tbl = str(item[0]), str(item[1])
        id_strings.extend([sch, tbl, sch.lower(), tbl.lower()])
        # Split snake/compound identifiers into pieces for matching.
        id_strings.extend(re.split(r"[_\W]+", sch.lower()))
        id_strings.extend(re.split(r"[_\W]+", tbl.lower()))
    id_strings = [s for s in id_strings if s and len(s) >= 3]
    sample_vals: list[str] = []
    for _br, cols in (samples_map or {}).items():
        for _col, vals in (cols or {}).items():
            for v in vals or []:
                s = str(v).strip()
                if s:
                    sample_vals.append(s)

    id_lower = {s.lower() for s in id_strings}
    pool = list(dict.fromkeys([*id_strings, *sample_vals]))[:800]

    def _token_hits_catalog(tok: str) -> bool:
        """
        Cycle 80: tight catalog hit — short fragments must not match inside
        grammar words (ben/bee/een ⊂ been). Fuzzy stricter for short tokens.
        """
        key = tok.lower()
        if key in id_lower:
            return True
        # Containment only with fragments long enough to be meaningful brands/schemas.
        for s in id_lower:
            if len(s) < 5:
                continue
            if key in s or (len(key) >= 5 and s in key):
                return True
        try:
            from schema_grounding import fuzzy_match_sample

            # Dupont(6)↔dupoint(7) ≈ 0.92; short grammar words must not soft-match.
            thr = 0.90 if len(key) <= 5 else 0.84
            if pool and fuzzy_match_sample(tok, pool, threshold=thr):
                return True
        except Exception:  # noqa: BLE001
            return False
        return False

    out: list[str] = []
    # ProperNouns (Dupont) plus any token that fuzzy-matches a catalog schema/table
    # fragment — Cycle 79: normalize may lowercase Dupont→dupoint, so ProperNoun-only
    # missed live soft-brand attach (91ada6780f73 Soft brand: none).
    # Cycle 80: grammar/aux skip + tight match so "been" never becomes a brand.
    candidates: list[str] = [m.group(1).strip() for m in _PROPER_NOUN_RE.finditer(q)]
    for tok in re.findall(r"\b[A-Za-z][A-Za-z0-9]{3,}\b", q or ""):
        if tok not in candidates:
            candidates.append(tok)
    for tok in candidates:
        key = tok.lower()
        if key in have or key in _STOP or key in _SOFT_BRAND_SKIP or len(tok) < 3:
            continue
        # Skip if already inside a multi-word extracted entity.
        if any(key in e.lower().split() for e in (existing or [])):
            continue
        if _token_hits_catalog(tok):
            have.add(key)
            out.append(tok)
    return out


def soft_brand_token_hits_catalog(
    tok: str,
    catalog: SqlCatalog,
    *,
    samples_map: dict[str, dict[str, list[str]]] | None = None,
) -> bool:
    """Test helper / diagnostics: whether a token would hit catalog under Cycle 80 rules."""
    # Reuse extract path with a synthetic question containing only this token.
    brands = extract_soft_brand_entities(
        tok if tok[:1].isupper() else tok,
        catalog,
        samples_map=samples_map or {},
        existing=[],
    )
    # Lowercase-only tokens still scanned; also try as-is in a mini sentence.
    if any(b.lower() == tok.lower() for b in brands):
        return True
    brands2 = extract_soft_brand_entities(
        f"Which {tok} product?",
        catalog,
        samples_map=samples_map or {},
        existing=[],
    )
    return any(b.lower() == tok.lower() for b in brands2)


def attach_entity_hit_hints(
    ctx: Any,
    catalog: SqlCatalog | None = None,
    *,
    fetch_fn: _FetchFn | None = None,
) -> dict[str, list[str]]:
    """Populate entity hits + Samples + Did-you-mean corrections on ctx."""
    cat = catalog or get_catalog()
    originals = list(getattr(ctx, "extracted_entities", None) or [])
    entities = list(originals)
    question = str(getattr(ctx, "user_question", "") or "")
    total_wall = _entity_probe_total_wall_s()
    first_wall = min(_entity_probe_wall_s(), total_wall)
    t0, deadline = _probe_deadline(wall_s=first_wall)
    total_deadline = t0 + total_wall
    try:
        from jev_trace import trace_stdout

        trace_stdout(
            f"Entity probes start wall={first_wall:.1f}s total={total_wall:.1f}s"
        )
    except Exception:  # noqa: BLE001
        pass
    # Cycle 74: soft brands FIRST (schema/table fuzzy; samples not required).
    soft = extract_soft_brand_entities(
        question, cat, samples_map={}, existing=entities
    )
    soft_only_keys = {str(s).strip().lower() for s in soft if str(s).strip()}
    try:
        ctx.soft_brand_hints = list(soft)
    except Exception:  # noqa: BLE001
        pass
    try:
        from jev_trace import trace_stdout

        if soft:
            entities = list(entities) + soft
            ctx.extracted_entities = list(entities)
            trace_stdout("Soft brand entities → " + ", ".join(soft))
        else:
            trace_stdout("Soft brand entities: (none)")
    except Exception:  # noqa: BLE001
        if soft:
            entities = list(entities) + soft
            try:
                ctx.extracted_entities = list(entities)
            except Exception:  # noqa: BLE001
                pass

    # Cycle 90: no entities after soft-brand → skip live probe wall (~2s).
    ents_now = [e for e in entities if str(e).strip()]
    if not ents_now:
        try:
            ctx.entity_probe_reason = "no_entities"
            ctx.entity_hit_tables = []
            ctx.entity_table_candidates = list(
                getattr(ctx, "entity_table_candidates", None) or []
            )
            ctx.entity_corrections = []
            ctx.clarified_question = ""
        except Exception:  # noqa: BLE001
            pass
        try:
            from jev_trace import trace_stdout

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            trace_stdout(
                f"Entity probes skipped (no_entities); samples=0; "
                f"hit_tables=0; candidates=0; ms={elapsed_ms}"
            )
            trace_stdout(
                "Entity hit hints: (none; reason=no_entities; samples=0)"
            )
        except Exception:  # noqa: BLE001
            pass
        return {}

    # Bind short per-query timeout + remaining wall (Cycle 71).
    effective_fetch = fetch_fn
    if effective_fetch is None and _resolve_probe_fetch(None) is not None:
        effective_fetch = _make_deadline_probe_fetch(deadline)
    # Categorical samples for Architect catalog lines
    samples_map = collect_categorical_samples(
        cat, fetch_fn=effective_fetch, question=question, deadline=deadline
    )
    # Broader vocab (names + categoricals) for case/typo resolution of ANY entity
    vocab_map = collect_entity_vocab_samples(
        cat, fetch_fn=effective_fetch, question=question, deadline=deadline
    )
    # Merge vocab into samples for catalog display when categorical empty
    merged_for_catalog = dict(samples_map)
    for br, cols in vocab_map.items():
        bucket = dict(merged_for_catalog.get(br) or {})
        for col, vals in cols.items():
            if col not in bucket:
                bucket[col] = vals
        if bucket:
            merged_for_catalog[br] = bucket

    if merged_for_catalog:
        try:
            ctx.categorical_samples = merged_for_catalog
            ctx.catalog_context = build_catalog_context(
                cat, categorical_samples=merged_for_catalog
            )
        except Exception:  # noqa: BLE001
            pass

    resolved, corrections = resolve_entities_to_catalog_spelling(
        entities, vocab_map or samples_map
    )
    if corrections:
        try:
            from question_clarify import rewrite_question_with_corrections
            from jev_trace import trace_stdout

            clarified = rewrite_question_with_corrections(question, corrections)
            ctx.entity_corrections = corrections
            ctx.clarified_question = clarified
            trace_stdout(
                "Entity spelling resolved → "
                + ", ".join(f"{a}→{b}" for a, b in corrections)
            )
            if clarified and clarified != question:
                trace_stdout(f"Did you mean: {clarified}")
        except Exception:  # noqa: BLE001
            ctx.entity_corrections = corrections
            ctx.clarified_question = question
        entities = resolved or entities
        try:
            ctx.extracted_entities = entities
        except Exception:  # noqa: BLE001
            pass
    else:
        try:
            ctx.entity_corrections = []
            ctx.clarified_question = ""
        except Exception:  # noqa: BLE001
            pass

    fetch_resolved = effective_fetch is not None or _resolve_probe_fetch(None) is not None
    hits, _probe_ok = collect_entity_hits(
        entities,
        cat,
        fetch_fn=effective_fetch,
        question=question,
        deadline=deadline,
    )
    reason = _probe_unavailable_reason(
        entities=entities,
        fetch_ok=fetch_resolved,
        probe_ok=_probe_ok,
        hits=hits,
    )
    # Cycle 73: retry only within remaining TOTAL wall budget.
    if reason == "probe_error_or_timeout" and entities:
        remaining = float(total_deadline) - time.perf_counter()
        retry_cap = min(_entity_probe_retry_wall_s(), max(0.0, remaining))
        if remaining >= 0.2 and retry_cap >= 0.2:
            try:
                from jev_trace import trace_stdout

                trace_stdout(
                    f"Entity probes retry wall={retry_cap:.1f}s "
                    f"(remaining total={remaining:.1f}s)"
                )
            except Exception:  # noqa: BLE001
                pass
            retry_deadline = min(total_deadline, time.perf_counter() + retry_cap)
            retry_fetch = fetch_fn
            if retry_fetch is None and _resolve_probe_fetch(None) is not None:
                retry_fetch = _make_deadline_probe_fetch(retry_deadline)
            if retry_fetch is not None:
                hits2, ok2 = collect_entity_hits(
                    entities,
                    cat,
                    fetch_fn=retry_fetch,
                    question=question,
                    deadline=retry_deadline,
                )
                if hits2:
                    hits = hits2
                _probe_ok = bool(_probe_ok or ok2)
                reason = _probe_unavailable_reason(
                    entities=entities,
                    fetch_ok=True,
                    probe_ok=_probe_ok,
                    hits=hits,
                )
        else:
            try:
                from jev_trace import trace_stdout

                trace_stdout("Entity probes retry skipped (total wall exhausted)")
            except Exception:  # noqa: BLE001
                pass

    # Cycle 85 Lock D: product-amount + no_hits → probe shape-expanded tables
    # (TM/punct fold already in _entity_exists_in_table) under remaining wall.
    if (
        reason == "no_hits_in_candidates"
        and entities
        and question_wants_product_amount(question)
    ):
        remaining = float(total_deadline) - time.perf_counter()
        if remaining >= 0.35:
            try:
                from jev_trace import trace_stdout

                trace_stdout(
                    f"Entity probes shape-expand pass wall={remaining:.1f}s "
                    "(product-amount no_hits)"
                )
            except Exception:  # noqa: BLE001
                pass
            expand_deadline = min(total_deadline, time.perf_counter() + min(2.0, remaining))
            shape_brs = expand_shape_candidates_from_catalog(
                question, cat, existing=[], k=8
            )
            fetch3 = effective_fetch
            if fetch3 is None:
                fetch3 = _make_deadline_probe_fetch(expand_deadline)
            if fetch3 is not None and shape_brs:
                for ent in entities:
                    if _probe_wall_exceeded(expand_deadline):
                        break
                    for br in shape_brs:
                        if _probe_wall_exceeded(expand_deadline):
                            break
                        parsed = _parse_bracketed_table(br)
                        if not parsed:
                            continue
                        sch, tbl = cat.resolve_table_key(parsed[0], parsed[1])
                        if not cat.has_table(sch, tbl):
                            continue
                        cols = _probe_columns(cat, sch, tbl) or []
                        if not cols:
                            cols = _stringish_probe_columns(
                                cat, sch, tbl, list(cat.columns(sch, tbl) or [])[:4]
                            )
                        for col in cols[:3]:
                            if _probe_wall_exceeded(expand_deadline):
                                break
                            if _entity_exists_in_table(
                                fetch3, table=br, col=col, ent=str(ent)
                            ):
                                hits.setdefault(str(ent), [])
                                if br not in hits[str(ent)]:
                                    hits[str(ent)].append(br)
                                _probe_ok = True
                                break
                reason = _probe_unavailable_reason(
                    entities=entities,
                    fetch_ok=True,
                    probe_ok=_probe_ok,
                    hits=hits,
                )

    # Cycle 80 Lock B: soft-brand-only entities with zero probe hits are ungrounded
    # schema hints — drop from extracted_entities so Auditor cannot force WHERE
    # (live 0a1449bac6e5: been → no_hits → still forced N'been').
    original_keys = {str(e).strip().lower() for e in originals if str(e).strip()}
    hit_entity_keys = {str(k).strip().lower() for k in (hits or {}) if str(k).strip()}
    dropped_ungrounded: list[str] = []
    if soft_only_keys:
        kept_ents: list[str] = []
        for e in entities:
            key = str(e).strip().lower()
            if (
                key in soft_only_keys
                and key not in original_keys
                and key not in hit_entity_keys
            ):
                dropped_ungrounded.append(str(e).strip())
                continue
            kept_ents.append(e)
        if dropped_ungrounded:
            entities = kept_ents
            try:
                ctx.extracted_entities = list(entities)
                ctx.soft_brand_ungrounded = list(dropped_ungrounded)
            except Exception:  # noqa: BLE001
                pass
            try:
                from jev_trace import trace_stdout

                trace_stdout(
                    "Soft brand ungrounded (dropped for filters) → "
                    + ", ".join(dropped_ungrounded)
                )
            except Exception:  # noqa: BLE001
                pass
            # Recompute probe reason after drop (may become no_entities).
            reason = _probe_unavailable_reason(
                entities=entities,
                fetch_ok=fetch_resolved,
                probe_ok=_probe_ok,
                hits=hits,
            )

    block = format_entity_hit_block(hits, entities)
    tables: list[str] = []
    seen: set[str] = set()
    for brs in hits.values():
        for br in brs:
            key = br.lower()
            if key in seen:
                continue
            seen.add(key)
            tables.append(br)
    candidates = build_entity_table_candidates(question, entities, cat)
    n_samp = sum(
        len(v)
        for cols in (merged_for_catalog or {}).values()
        for v in (cols or {}).values()
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    try:
        ctx.entity_hit_block = block
        ctx.entity_hit_tables = tables
        ctx.entity_hits = hits
        ctx.entity_probe_reason = reason
        ctx.entity_table_candidates = candidates
        if not hasattr(ctx, "soft_brand_ungrounded"):
            ctx.soft_brand_ungrounded = list(dropped_ungrounded)
    except Exception:  # noqa: BLE001
        pass
    try:
        from jev_trace import trace_stdout

        trace_stdout(
            f"Entity probes done reason={reason}; samples={n_samp}; "
            f"hit_tables={len(tables)}; candidates={len(candidates)}; "
            f"ms={elapsed_ms:.0f}"
        )
        if tables:
            trace_stdout(
                "Entity hit hints → "
                + "; ".join(
                    f'"{e}" in {", ".join(hits[e])}' for e in hits
                )
            )
        else:
            trace_stdout(
                f"Entity hit hints: (none; reason={reason}; samples={n_samp})"
            )
        if candidates and entities:
            trace_stdout(
                "Entity table candidates → " + ", ".join(candidates[:12])
            )
    except Exception:  # noqa: BLE001
        pass
    return hits


def probe_entities_in_catalog(
    entities: list[str],
    catalog: SqlCatalog,
    *,
    fetch_fn: _FetchFn | None = None,
    max_tables: int = 24,
    question: str = "",
) -> tuple[bool, list[str]]:
    """
    True if every non-year entity is found in at least one entity-display table.
    Prefer question-mentioned / token-overlapping tables. Fail-open when fetch unavailable.
    """
    ents = [
        e
        for e in (entities or [])
        if str(e).strip() and not re.fullmatch(r"20\d{2}", str(e).strip())
    ]
    if not ents:
        return True, []
    hits, probe_ok = collect_entity_hits(
        ents,
        catalog,
        fetch_fn=fetch_fn,
        max_tables=max_tables,
        question=question,
    )
    if not probe_ok:
        return True, []
    missing = [e for e in ents if not hits.get(e)]
    return (len(missing) == 0), missing

def build_data_architect_prompt(ctx: Any) -> str:
    """Senior Data Architect prompt — table + SQL JSON with entity hit hints."""
    entities = getattr(ctx, "extracted_entities", None) or []
    ent_txt = ", ".join(f"'{e}'" for e in entities) if entities else "(none)"
    hit_block = str(getattr(ctx, "entity_hit_block", "") or "").strip()
    if not hit_block:
        hit_block = format_entity_hit_block({}, list(entities))
    hit_tables = list(getattr(ctx, "entity_hit_tables", None) or [])
    candidates = list(getattr(ctx, "entity_table_candidates", None) or [])
    if not candidates and entities:
        try:
            candidates = build_entity_table_candidates(
                str(getattr(ctx, "user_question", "") or ""),
                list(entities),
            )
        except Exception:  # noqa: BLE001
            candidates = []
    cand_txt = ", ".join(candidates) if candidates else "(none)"
    # Cycle 74/75: prune when grounded (hits); ranked top-K when ungrounded.
    # Never blind top-8 lock; never force full ~159 when a ranked shortlist exists.
    focus: list[str] = []
    grounded = bool([h for h in hit_tables if str(h).strip()])
    question = str(getattr(ctx, "user_question", "") or "")
    if grounded:
        seen_f: set[str] = set()
        for br in list(hit_tables) + list(candidates):
            key = normalize_bracketed_table(br)
            if not key or key in seen_f:
                continue
            seen_f.add(key)
            focus.append(br)
    else:
        top_k = _architect_ungrounded_top_k()
        seen_u: set[str] = set()
        expanded: list[str] = []
        try:
            expanded = build_entity_table_candidates(
                question,
                list(entities),
                k=top_k,
            )
        except Exception:  # noqa: BLE001
            expanded = []
        for br in list(candidates) + list(expanded):
            key = normalize_bracketed_table(br)
            if not key or key in seen_u:
                continue
            seen_u.add(key)
            focus.append(br)
            if len(focus) >= top_k:
                break
    catalog = (
        getattr(ctx, "catalog_context", "")
        or getattr(ctx, "schema_ddl", "")
        or ""
    )
    catalog_label = "FULL DATABASE CATALOG"
    if focus:
        try:
            from sql_catalog import get_catalog

            cat = get_catalog()
            pruned = build_catalog_context_for_tables(
                cat,
                focus,
                categorical_samples=getattr(ctx, "categorical_samples", None),
            )
            if pruned.strip():
                catalog = pruned
                if grounded:
                    catalog_label = "PRUNED DATABASE CATALOG"
                    try:
                        from jev_trace import trace_stdout

                        trace_stdout(
                            f"Architect catalog pruned tables={len(focus)}"
                        )
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    catalog_label = "RANKED TOP-K DATABASE CATALOG"
                    try:
                        from jev_trace import trace_stdout

                        trace_stdout(
                            f"Architect catalog top_k={len(focus)} (ungrounded)"
                        )
                    except Exception:  # noqa: BLE001
                        pass
            else:
                try:
                    from jev_trace import trace_stdout

                    if grounded:
                        trace_stdout("Architect catalog full (prune empty)")
                    else:
                        trace_stdout("Architect catalog full (ungrounded)")
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            try:
                from jev_trace import trace_stdout

                if grounded:
                    trace_stdout("Architect catalog full (prune failed)")
                else:
                    trace_stdout("Architect catalog full (ungrounded)")
            except Exception:  # noqa: BLE001
                pass
    else:
        try:
            from jev_trace import trace_stdout

            if grounded:
                trace_stdout("Architect catalog full")
            else:
                trace_stdout("Architect catalog full (ungrounded)")
        except Exception:  # noqa: BLE001
            pass
    samples = str(getattr(ctx, "grounding_block", "") or "").strip()
    sample_note = ""
    if samples and "Rows:" in samples and len(samples) < 2500:
        # Avoid duplicating full catalog; only append if grounding adds samples.
        if "sample" in samples.lower() or "verified" in samples.lower():
            sample_note = f"\nVerified / sample grounding:\n{samples}\n"
    hist = ""
    try:
        from chat_memory import format_chat_history_block

        hist = format_chat_history_block(getattr(ctx, "chat_history", None)) or ""
    except Exception:  # noqa: BLE001
        hist = ""
    hist_block = f"\n{hist}\n" if hist else ""
    allowlist_rule = ""
    if entities and not hit_tables and candidates:
        allowlist_rule = (
            "- Prefer CANDIDATE TABLES as ranked hints for selected_table; "
            "you may pick any table in the catalog below if it better matches "
            "the question (hints are not a hard lock). "
            "Use entity_not_found only if no plausible catalog table exists.\n"
        )
    elif entities and hit_tables:
        allowlist_rule = (
            "- Prefer ENTITY HIT HINT tables; selected_table should be one of them "
            "when present.\n"
        )
    return (
        "You are a Senior Data Architect (Sql_Generator).\n\n"
        "You receive:\n"
        f"1) {catalog_label} — each line is:\n"
        "   Table: [schema].[table] | Columns: [...] | Rows: {n}\n"
        f"{catalog}\n\n"
        "2) ENTITY HIT HINTS (read-only probes — which tables actually contain "
        "the extracted strings):\n"
        f"{hit_block}\n"
        f"3) CANDIDATE TABLES (catalog-ranked shortlist): {cand_txt}\n"
        f"{sample_note}"
        f"4) USER QUESTION: {question}\n"
        f"5) EXTRACTED ENTITIES: [{ent_txt}]\n"
        f"{hist_block}"
        "Hard rules:\n"
        f"{allowlist_rule}"
        "- Prefer tables listed in ENTITY HIT HINTS when present.\n"
        "- If Samples list categorical values, match the user's filter to those "
        "values case-insensitively; if the user misspells lightly OR uses a near "
        "plural/singular (e.g. Notices vs Notice), use the closest Samples spelling "
        "in N'...' (exact Sample text — do not invent new values).\n"
        "- Filters: prefer LOWER(col) = LOWER(N'…') OR use the exact Samples casing.\n"
        "- Never pick a table with Rows: 0 for entity filters unless the user "
        "named that table.\n"
        "- Never invent tables/columns/joins. Use only catalog FKs for joins.\n"
        "- Use exact [schema].[table]. READ-ONLY SELECT/WITH. String literals as N'...'.\n"
        "- \"Combined\" / \"total\" / \"sum of\" for multiple entities → ONE aggregate "
        "row (SUM), filter with IN (...), do NOT GROUP BY the entity dimension "
        "unless the user asked for a breakdown (per/each/by).\n"
        "- If the user asks for a breakdown (per/each/by), you MUST use GROUP BY "
        "and return multiple rows — never collapse to one number.\n"
        "- Top-N / list questions → return multiple rows with a text dimension + "
        "metric (TOP (N)); never collapse to a single scalar.\n"
        "- Open lists → TOP (100).\n"
        "Output ONLY JSON:\n"
        '{"selected_table":"[schema].[table]","sql":"SELECT ..."}\n'
        "If entities cannot exist in any non-empty table:\n"
        '{"selected_table":null,"sql":null,"entity_not_found":true}'
    )

def parse_architect_json(raw: str) -> dict[str, Any]:
    """Parse Data Architect JSON; also accept ```sql fences."""
    text = (raw or "").strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.I)
    text = re.sub(r"```\s*$", "", text).strip()
    out: dict[str, Any] = {
        "selected_table": "",
        "sql": "",
        "entity_not_found": False,
    }
    try:
        import json

        data = json.loads(text)
        if isinstance(data, dict):
            out["selected_table"] = str(data.get("selected_table") or "").strip()
            out["sql"] = str(data.get("sql") or data.get("sql_query") or "").strip()
            out["entity_not_found"] = bool(data.get("entity_not_found"))
            if data.get("selected_table") is None and data.get("sql") is None:
                out["entity_not_found"] = True
            return out
    except Exception:  # noqa: BLE001
        pass
    m = re.search(
        r"\{[^{}]*\"selected_table\"[^{}]*\"sql\"[^{}]*\}",
        text,
        flags=re.DOTALL | re.I,
    )
    if m:
        try:
            import json

            data = json.loads(m.group(0))
            if isinstance(data, dict):
                out["selected_table"] = str(data.get("selected_table") or "").strip()
                out["sql"] = str(data.get("sql") or "").strip()
                out["entity_not_found"] = bool(data.get("entity_not_found"))
                return out
        except Exception:  # noqa: BLE001
            pass
    # Fence / plain SQL fallback
    try:
        from sql_execute_step import parse_sql_generator_query

        sql = parse_sql_generator_query(raw) or ""
    except Exception:  # noqa: BLE001
        sql = ""
    out["sql"] = sql
    if sql:
        tm = re.search(
            r"\bfrom\s+(\[[^\]]+\]\s*\.\s*\[[^\]]+\])",
            sql,
            flags=re.I,
        )
        if tm:
            out["selected_table"] = re.sub(r"\s+", "", tm.group(1))
    return out


def run_data_architect(ctx: Any, *, repair_instruction: str = "") -> dict[str, Any]:
    """
    Agent 2 — Data Architect. Fills selected_table + generated_sql on ctx.
    Uses Sql_Generator LLM turn; returns parsed architect dict.
    """
    import aurix_core as core
    from agent_runner import agent_llm_turn
    from network_wall import AgentTurnTimeout

    prompt = build_data_architect_prompt(ctx)
    if repair_instruction:
        prompt = (
            f"{prompt}\n\nREPAIR REQUEST: {repair_instruction}\n"
            f"Previous SQL:\n{getattr(ctx, 'generated_sql', '') or '(none)'}\n"
            "Output corrected JSON only."
        )
    try:
        raw = agent_llm_turn(core.Sql_Generator, prompt, sender=core.user_proxy)
    except AgentTurnTimeout:
        return {"selected_table": "", "sql": "", "entity_not_found": False, "timeout": True}
    parsed = parse_architect_json(raw)
    if parsed.get("entity_not_found"):
        ctx.entity_not_found = True
        ctx.selected_table = ""
        ctx.generated_sql = ""
    else:
        ctx.set_architect_result(
            selected_table=str(parsed.get("selected_table") or ""),
            sql=str(parsed.get("sql") or ""),
        )
    try:
        from jev_trace import trace_stdout

        if ctx.entity_not_found:
            trace_stdout("Entity not found in any table")
        elif ctx.selected_table:
            trace_stdout(f"Data Architect selected {ctx.selected_table}")
        if ctx.generated_sql:
            trace_stdout(f"Data Architect SQL:\n{ctx.generated_sql}")
    except Exception:  # noqa: BLE001
        pass
    parsed["raw"] = raw
    return parsed

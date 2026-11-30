"""Pre-execute intent audit: question + SQL + schema before Sql_tool runs."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "intent_judge.txt"

INTENT_JUDGE_SYSTEM = (
    _PROMPT_PATH.read_text(encoding="utf-8") if _PROMPT_PATH.is_file() else ""
)


def _parse_verdict_json(raw: str) -> dict[str, Any] | None:
    text = (raw or "").strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.I)
    text = re.sub(r"```\s*$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[^{}]*(?:is_valid|is_intent_match)[^{}]*\}", text, flags=re.DOTALL)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None
    if "is_intent_match" in data:
        matched = bool(data.get("is_intent_match"))
    elif "is_valid" in data:
        matched = bool(data.get("is_valid"))
    else:
        return None
    reason = str(
        data.get("reason") or data.get("explanation") or ""
    ).strip()
    fix = str(data.get("fix_instruction") or reason).strip()
    return {
        "is_intent_match": matched,
        "explanation": reason,
        "fix_instruction": fix if fix else (
            "Rewrite sql_query so filters and aggregation match the user question."
            if not matched
            else ""
        ),
        "source": "llm_semantic",
    }


def _question_wants_top_n(question: str) -> bool:
    return bool(re.search(r"\btop\s+\d+\b", question or "", re.I))


try:
    from english_fillers import ENGLISH_FUNCTION_WORDS as _ENGLISH_FUNCTION_WORDS
except Exception:  # noqa: BLE001
    _ENGLISH_FUNCTION_WORDS = frozenset()

_ENTITY_FILLER = frozenset(
    {
        "our",
        "the",
        "a",
        "an",
        "of",
        "for",
        "on",
        "in",
        "at",
        "to",
        "and",
        "or",
        "are",
        "is",
        "was",
        "were",
        "be",
        "how",
        "many",
        "much",
        "what",
        "which",
        "who",
        "total",
        "number",
        "count",
        "clients",
        "customers",
        "orders",
        "products",
        "employees",
        "we",
        "do",
        "does",
        "have",
        "has",
        # Cycle 80: aux/grammar must never force WHERE (been from "have been placed").
        "been",
        "being",
        "had",
        "having",
        "am",
        "did",
        "done",
        "placed",
        "place",
    }
) | frozenset(_ENGLISH_FUNCTION_WORDS)


def _product_like_phrases(question: str) -> list[str]:
    """Legacy fallback — prefer extracted_entities when available."""
    q = question or ""
    found: list[str] = []
    for m in re.finditer(r"[\"']([^\"']{3,80})[\"']", q):
        found.append(m.group(1).strip())
    # Title-ish multi-word names (Kevlar Gloves), not "of our clients are in …".
    for m in re.finditer(
        r"\b([A-Z][a-zA-Z0-9]+(?:\s+[A-Z][a-zA-Z0-9]+){1,4})\b",
        q,
    ):
        phrase = m.group(1).strip()
        if phrase and not _question_wants_top_n(q):
            found.append(phrase)
    return list(dict.fromkeys(p for p in found if len(p) >= 3))


def _entities_for_where_check(
    question: str,
    extracted_entities: list[str] | None,
    *,
    skip_entities: list[str] | None = None,
) -> list[str]:
    """
    Concrete filter values only (case preserved for messages).
    Prefer extractor output — never treat 'our clients are in Europe' as one entity.
    Cycle 80: skip_entities = ungrounded soft-brand tokens (no probe hits).
    """
    skip = {
        str(x).strip().lower()
        for x in (skip_entities or [])
        if str(x).strip()
    }
    out: list[str] = []
    seen: set[str] = set()
    for e in extracted_entities or []:
        s = str(e or "").strip()
        if not s or re.fullmatch(r"20\d{2}", s):
            continue
        key = s.lower()
        if key in seen or key in _ENTITY_FILLER or key in skip:
            continue
        # Drop multi-token phrases that are mostly filler ("our clients are in Europe").
        tokens = [t for t in re.split(r"\s+", key) if t]
        content = [t for t in tokens if t not in _ENTITY_FILLER and len(t) > 1]
        if len(tokens) >= 3 and len(content) <= 1 and content:
            s = content[0].title() if content[0].islower() else content[0]
            key = s.lower()
            if key in _ENTITY_FILLER or key in skip:
                continue
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    if out:
        return out
    return _product_like_phrases(question)


def _sql_has_where_clause(sql: str) -> bool:
    return bool(re.search(r"\bwhere\b", sql or "", re.I))


def _where_clause_text(sql: str) -> str:
    m = re.search(r"\bwhere\b(.*?)(?:\bgroup\s+by\b|\border\s+by\b|\bhaving\b|$)", sql or "", re.I | re.S)
    return (m.group(1) if m else "") or ""


def _sql_filters_entity(sql: str, phrase: str) -> bool:
    """Case-insensitive: entity (or its content tokens) must appear in SQL/WHERE."""
    where = _where_clause_text(sql).lower()
    body = (sql or "").lower()
    hay = where or body
    pl = (phrase or "").strip().lower()
    if not pl:
        return True
    if pl in hay:
        return True
    tokens = [
        t
        for t in re.split(r"\s+", pl)
        if len(t) > 1 and t not in _ENTITY_FILLER
    ]
    if not tokens:
        return True
    # Single meaningful token (Europe / Kevlar): case-insensitive substring.
    if len(tokens) == 1:
        return tokens[0] in hay
    # Multi-word product: require all content tokens (case-insensitive).
    return all(t in hay for t in tokens)


def _sql_entity_in_where(sql: str, phrase: str) -> bool:
    """Entity filter must appear under WHERE (not only in SELECT aliases)."""
    if not _sql_has_where_clause(sql):
        return False
    return _sql_filters_entity(sql, phrase)


def _sql_entity_in_where_relaxed(
    sql: str,
    phrase: str,
    *,
    entity_corrections: list[tuple[str, str]] | None = None,
) -> bool:
    """
    Cycle 83: accept original entity OR Samples/soft-plural corrected form in WHERE
    so Notices→Notice / catalog spelling repairs do not trip the Auditor.
    """
    if _sql_entity_in_where(sql, phrase):
        return True
    pl = (phrase or "").strip().lower()
    for a, b in entity_corrections or []:
        al, bl = str(a or "").strip().lower(), str(b or "").strip().lower()
        if not al or not bl:
            continue
        if al == pl and _sql_entity_in_where(sql, str(b).strip()):
            return True
        if bl == pl and _sql_entity_in_where(sql, str(a).strip()):
            return True
    # Soft-plural stem of last token (Notices↔Notice) without requiring Samples.
    try:
        from schema_grounding import _soft_plural_stems

        parts = (phrase or "").strip().split()
        if len(parts) >= 2:
            last = parts[-1]
            for st in _soft_plural_stems(last):
                if st == last.lower():
                    continue
                alt = " ".join(parts[:-1] + [st])
                if _sql_entity_in_where(sql, alt):
                    return True
    except Exception:  # noqa: BLE001
        pass
    return False


_SQL_BRACKET_TABLE_RE = re.compile(
    r"\b(?:from|join)\s+\[(?P<sch>[^\]]+)\]\s*\.\s*\[(?P<tbl>[^\]]+)\]",
    re.I,
)
_SQL_DOT_TABLE_RE = re.compile(
    r"\b(?:from|join)\s+(?P<sch>[A-Za-z_][\w]*)\s*\.\s*(?P<tbl>[A-Za-z_][\w]*)\b",
    re.I,
)


def _normalize_table_key(sch: str, tbl: str) -> tuple[str, str]:
    """Map [dbo].[schema.table] encoded forms back to (schema, table)."""
    s = (sch or "").lower()
    t = (tbl or "").lower()
    if s == "dbo" and "." in t:
        parts = t.split(".", 1)
        if len(parts) == 2 and parts[0] and parts[1]:
            return (parts[0], parts[1])
    return (s, t)


def _sql_table_keys(sql: str) -> set[tuple[str, str]]:
    keys: set[tuple[str, str]] = set()
    for m in _SQL_BRACKET_TABLE_RE.finditer(sql or ""):
        keys.add(_normalize_table_key(m.group("sch"), m.group("tbl")))
    for m in _SQL_DOT_TABLE_RE.finditer(sql or ""):
        keys.add(_normalize_table_key(m.group("sch"), m.group("tbl")))
    return keys


# Common English nouns that often equal catalog table names. Alone they are NOT
# an explicit user table reference (Cycle 79: "products" ↛ force [dbo].[products]).
_VOCAB_TABLE_TOKENS = frozenset(
    {
        "product",
        "products",
        "order",
        "orders",
        "customer",
        "customers",
        "client",
        "clients",
        "item",
        "items",
        "employee",
        "employees",
        "user",
        "users",
        "invoice",
        "invoices",
        "sale",
        "sales",
        "info",
        "data",
        "table",
        "tables",
        "record",
        "records",
        "row",
        "rows",
        "category",
        "categories",
    }
)


def _question_explicitly_names_ref(question: str, schema: str, table: str) -> bool:
    """
    True only when the user text clearly names this catalog table.

    Cycle 79: vocabulary words ("products", "orders") and normalize-injected
    schema/table appendages must NOT count. Require bracketed/dotted form, or
    both a non-stop schema fragment AND a non-vocab table token in the text.
    """
    q = question or ""
    if not q or not table:
        return False
    q_compact = re.sub(r"\s+", "", q.lower())
    sch = (schema or "").strip()
    tbl = (table or "").strip()
    sch_l, tbl_l = sch.lower(), tbl.lower()
    # Explicit [schema].[table] or schema.table
    if sch_l and f"[{sch_l}].[{tbl_l}]" in q_compact.replace("_", ""):
        return True
    if sch_l and f"{sch_l}.{tbl_l}" in q_compact:
        return True
    if f"[{tbl_l}]" in q_compact and sch_l and sch_l.replace("_", "") in q_compact.replace("_", ""):
        return True
    # Bare table token — never if it's a common English/catalog vocab word.
    tbl_toks = [p for p in re.split(r"[_\s]+", tbl_l) if p]
    if not tbl_toks or all(t in _VOCAB_TABLE_TOKENS for t in tbl_toks):
        return False
    q_l = re.sub(r"[_\s]+", " ", q.lower())
    tbl_phrase = tbl_l.replace("_", " ")
    if tbl_phrase not in q_l and tbl_l not in q.lower():
        return False
    # Require an accompanying schema signal so normalize-appended bare table
    # names without user schema intent cannot force a rewrite alone.
    if not sch_l:
        return False
    sch_frags = [
        p
        for p in re.split(r"[_\s]+", sch_l)
        if len(p) >= 4 and p not in _VOCAB_TABLE_TOKENS and p not in _ENTITY_FILLER
    ]
    if not sch_frags:
        return False
    return any(frag in q.lower() for frag in sch_frags)


def _wrong_table_vs_linker(question: str, sql: str) -> dict[str, Any] | None:
    """
    Hard rewrite only when the question *explicitly* names a table.
    LLM owns table selection otherwise — do not force from English vocabulary
    (Cycle 79: "top products by amount" must not pin [dbo].[products]).
    """
    try:
        from schema_linker import linked_table_refs
        from sql_catalog import get_catalog_readonly

        cat = get_catalog_readonly()
        selected = linked_table_refs(question, k=2, catalog=cat)
    except Exception:  # noqa: BLE001
        return None
    if not selected:
        return None
    ref = selected[0]
    if not _question_explicitly_names_ref(question, ref.schema, ref.name):
        return None
    allowed = {r.key() for r in selected}
    sql_keys = _sql_table_keys(sql)
    if not sql_keys:
        return None
    if sql_keys & allowed:
        return None
    # Accept if SQL uses same table name as a selected linker table under any schema.
    top_names = {k[1] for k in allowed}
    if any(t in top_names for _, t in sql_keys):
        return None
    bracketed = cat.bracketed(ref.schema, ref.name)
    if bracketed.lower().replace(" ", "") in (sql or "").lower().replace(" ", ""):
        return None
    return {
        "is_intent_match": False,
        "explanation": (
            f"SQL uses {sorted(sql_keys)[:3]} but the question names "
            f"{bracketed} — rewrite against that table."
        ),
        "fix_instruction": (
            f"Rewrite sql_query using {bracketed} (do not invent other product tables). "
            "Filter with the product/name column and N'...' literals."
        ),
        "source": "heuristic_wrong_table",
    }

def _sql_uses_bracketed_table(sql: str, bracketed: str) -> bool:
    needle = (bracketed or "").lower().replace(" ", "")
    if not needle:
        return False
    return needle in (sql or "").lower().replace(" ", "")


def _wrong_table_vs_entity_hits(
    sql: str,
    hit_tables: list[str] | None,
    *,
    extracted_entities: list[str] | None = None,
    entity_hits: dict[str, list[str]] | None = None,
) -> dict[str, Any] | None:
    """
    If live probes found entities in specific tables, SQL must use one of them.
    No hardcoded table names — hit_tables come from probes.

    Cycle 81: if every hit-backed entity already appears as a SQL literal filter,
    trust Architect's table (same token can appear in unrelated tables — e.g.
    categorical "Both" in FoodReviews vs analysis_type on Eval tables).
    """
    hits = [h for h in (hit_tables or []) if str(h).strip()]
    if not hits:
        return None
    if any(_sql_uses_bracketed_table(sql, h) for h in hits):
        return None
    # Cycle 81: short single-token categorical values (e.g. analysis_type "Both")
    # can appear in many tables. If SQL already filters to them, do not force a
    # rewrite to an unrelated hit table. Multi-word product names stay hard-locked.
    ents: list[str] = []
    if entity_hits:
        ents = [str(k) for k in entity_hits.keys() if str(k).strip()]
    elif extracted_entities:
        ents = [str(e) for e in extracted_entities if str(e).strip()]
    def _weak_categorical_ents(items: list[str]) -> bool:
        if not items:
            return False
        for e in items:
            parts = [p for p in re.split(r"\s+", str(e).strip()) if p]
            if len(parts) != 1 or len(parts[0]) > 8:
                return False
            if parts[0].lower() in _ENTITY_FILLER:
                return False
        return True

    if (
        ents
        and _weak_categorical_ents(ents)
        and all(_sql_entity_in_where(sql, e) for e in ents)
    ):
        return None
    preferred = hits[0]
    others = ", ".join(hits[:4])
    return {
        "is_intent_match": False,
        "explanation": (
            f"SQL does not query a table where the entities were found "
            f"(entity hit hints: {others})."
        ),
        "fix_instruction": (
            f"Rewrite sql_query against {preferred} "
            "(prefer ENTITY HIT HINT tables). Keep N'...' entity filters; "
            "for combined/total across entities use one SUM with IN (...)."
        ),
        "source": "heuristic_entity_hit_table",
    }


def _wrong_table_vs_candidates(
    sql: str,
    candidates: list[str] | None,
    *,
    require: bool = False,
) -> dict[str, Any] | None:
    """
    Optional hard allowlist vs CANDIDATE TABLES.

    Cycle 75: callers must pass require=False when entity hits are empty
    (ungrounded) so Architect top-K / full-catalog freedom is not fought.
    Grounded table lock remains `_wrong_table_vs_entity_hits`.
    """
    if not require:
        return None
    cands = [c for c in (candidates or []) if str(c).strip()]
    if not cands:
        return None
    if any(_sql_uses_bracketed_table(sql, c) for c in cands):
        return None
    preferred = cands[0]
    others = ", ".join(cands[:6])
    return {
        "is_intent_match": False,
        "explanation": (
            f"SQL uses a table outside the CANDIDATE TABLES allowlist ({others})."
        ),
        "fix_instruction": (
            f"Rewrite sql_query against {preferred} (MUST pick from CANDIDATE TABLES "
            f"only: {others}). Keep N'...' entity filters."
        ),
        "source": "heuristic_candidate_allowlist",
    }


def _aggregation_mismatch(
    question: str,
    sql: str,
) -> dict[str, Any] | None:
    """
    Cycle 74: revenue/amount/highest must not be answered with COUNT-only SQL
    (and how-many should use COUNT). Fail closed — do not heuristic_pass skip.
    """
    q = (question or "").lower()
    s = (sql or "").lower()
    if not q or not s:
        return None
    wants_count = bool(
        re.search(r"\b(how many|number of|count of)\b", q)
    )
    wants_metric = bool(
        re.search(
            r"\b(revenue|total amount|amount spent|sum of|combined|"
            r"highest|total sales|total revenue|spent on)\b",
            q,
        )
        or (
            re.search(r"\b(total|sum|amount|revenue|spent)\b", q)
            and not wants_count
        )
    )
    has_count = "count(" in s
    has_sumish = bool(re.search(r"\b(sum|avg|min|max)\s*\(", s))
    if wants_metric and has_count and not has_sumish:
        return {
            "is_intent_match": False,
            "explanation": (
                "Question asks for a total/revenue/amount metric but SQL uses "
                "COUNT without SUM/AVG."
            ),
            "fix_instruction": (
                "Rewrite sql_query to aggregate the metric column with SUM "
                "(or appropriate AVG/MAX) for revenue/amount/total questions; "
                "do not use COUNT(*) alone unless the user asked how many."
            ),
            "source": "heuristic_agg_mismatch",
        }
    if wants_count and has_sumish and not has_count:
        return {
            "is_intent_match": False,
            "explanation": (
                "Question asks how many / count but SQL uses SUM/AVG without COUNT."
            ),
            "fix_instruction": (
                "Rewrite sql_query to use COUNT(*) (or COUNT DISTINCT) for "
                "how-many questions."
            ),
            "source": "heuristic_agg_mismatch",
        }
    return None


def _heuristic_intent_check(
    question: str,
    sql: str,
    *,
    entity_hit_tables: list[str] | None = None,
    extracted_entities: list[str] | None = None,
    entity_table_candidates: list[str] | None = None,
    skip_where_entities: list[str] | None = None,
    entity_corrections: list[tuple[str, str]] | None = None,
) -> dict[str, Any] | None:
    """Fast fail-closed checks only (entity hits + wrong table + time + entity filters)."""
    from question_time import parse_time_window, sql_has_date_predicate

    q = (question or "").strip()
    s = str(sql or "").strip()
    if not q or not s:
        return None

    agg_miss = _aggregation_mismatch(q, s)
    if agg_miss:
        return agg_miss

    hit_miss = _wrong_table_vs_entity_hits(
        s,
        entity_hit_tables,
        extracted_entities=extracted_entities,
    )
    if hit_miss:
        return hit_miss

    # Cycle 75: never hard-require shortlist when ungrounded — Architect may
    # correctly pick outside SCHEMA_CANDIDATE_TOP_K. Soft prefer is prompt-only.
    # Grounded lock is entity-hit check above; keep helper callable for tests.
    cand_miss = _wrong_table_vs_candidates(
        s,
        entity_table_candidates,
        require=False,
    )
    if cand_miss:
        return cand_miss

    wrong = _wrong_table_vs_linker(q, s)
    if wrong:
        return wrong

    tw = parse_time_window(q)
    if tw and not sql_has_date_predicate(s, []):
        return {
            "is_intent_match": False,
            "explanation": (
                f"The question specifies a time window ({tw.raw_phrase}) "
                "but the SQL has no date/year filter."
            ),
            "fix_instruction": (
                f"Add a WHERE clause that restricts rows to {tw.raw_phrase} "
                "using a date column from the linked schema (e.g. YEAR(<date_col>) or BETWEEN)."
            ),
            "source": "heuristic_time",
        }

    if not _question_wants_top_n(q):
        for phrase in _entities_for_where_check(
            q,
            extracted_entities,
            skip_entities=skip_where_entities,
        ):
            if not _sql_entity_in_where_relaxed(
                s, phrase, entity_corrections=entity_corrections
            ):
                return {
                    "is_intent_match": False,
                    "explanation": (
                        f"The user asked about '{phrase}' but the SQL WHERE clause "
                        "does not filter to that entity (case-insensitive)."
                    ),
                    "fix_instruction": (
                        f"Add a WHERE clause that restricts rows to '{phrase}' "
                        "using the matching catalog column; compare case-insensitively "
                        "(LOWER(col) = LOWER(N'…') or use the exact Samples spelling)."
                    ),
                    "source": "heuristic_entity",
                }

    return None


def _build_semantic_audit_prompt(
    question: str,
    sql: str,
    schema: str = "",
    *,
    extracted_entities: list[str] | None = None,
) -> str:
    schema_block = (schema or "").strip()[:6000]
    ents = ", ".join(f"'{e}'" for e in (extracted_entities or [])) or "(none)"
    return (
        "You are a Data Auditor. "
        f"User asked: {question}. "
        f"Extracted Entities: [{ents}]. "
        f"Generated SQL: {sql}. "
        f"Schema / catalog (excerpt):\n{schema_block}\n"
        "Pass if every extracted entity appears as a literal under WHERE/HAVING "
        "(case-insensitive), OR the question needs no entity filter "
        "(totals / how-many / breakdowns). "
        "Do NOT require the full English clause in SQL — only the entity value "
        "(e.g. Europe, not 'our clients are in Europe'). "
        "Respond in JSON: "
        '{"is_valid": bool, "reason": "...", "fix_instruction": "..."}.'
    )


def _run_intent_llm(user_prompt: str) -> str:
    import aurix_core as core
    from agent_runner import agent_llm_turn

    return agent_llm_turn(core.Intent_Judge, user_prompt, sender=core.user_proxy)


def _needs_semantic_intent_llm(
    question: str,
    sql: str,
    *,
    extracted_entities: list[str] | None = None,
    entity_hit_tables: list[str] | None = None,
    entity_table_candidates: list[str] | None = None,
) -> bool:
    """
    Cycle 70: call Intent LLM when aggregation shape looks risky.
    Cycle 76: ents + empty hits → ALWAYS force Intent LLM (even with candidates).
    Cycle 75 removed hard allowlist; skipping LLM left wrong-table SQL as
    heuristic_pass. Soft prefer stays prompt-side — Auditor must still judge.
    """
    ents = [e for e in (extracted_entities or []) if str(e).strip()]
    hits = [h for h in (entity_hit_tables or []) if str(h).strip()]
    if ents and not hits:
        return True
    q = (question or "").lower()
    s = (sql or "").lower()
    # Aggregation mismatch already fail-closed in heuristics; still force LLM
    # when how-many lacks COUNT or metric ask looks risky.
    if re.search(r"\b(how many|number of|count of)\b", q) or re.search(
        r"\bcount\b", q
    ):
        if "count(" not in s:
            return True
        return False
    if re.search(r"\b(revenue|amount spent|total revenue|highest)\b", q):
        if "count(" in s and "sum(" not in s:
            return True
    # Soft signal: SQL table outside candidates while ungrounded → LLM.
    cands = [c for c in (entity_table_candidates or []) if str(c).strip()]
    if ents and cands and not hits:
        return True
    return False


def judge_sql_intent(
    question: str,
    sql: str,
    schema: str,
    *,
    use_heuristic: bool | None = None,
    use_llm: bool | None = None,
    extracted_entities: list[str] | None = None,
    entity_hit_tables: list[str] | None = None,
    entity_table_candidates: list[str] | None = None,
    skip_where_entities: list[str] | None = None,
    entity_corrections: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """
    Agent 3 — Data Auditor.
    Returns dict with is_intent_match, explanation, fix_instruction, source.
    Fast heuristics first; semantic LLM audit when enabled.
    skip_where_entities: Cycle 80 ungrounded soft-brand tokens (no WHERE force).
    entity_corrections: Cycle 83 Samples/soft-plural pairs accepted in WHERE.
    """
    from API_unified import SQL_INTENT_JUDGE_ENABLED, SQL_INTENT_JUDGE_USE_LLM

    if use_heuristic is None:
        use_heuristic = SQL_INTENT_JUDGE_ENABLED
    if use_llm is None:
        use_llm = SQL_INTENT_JUDGE_ENABLED and SQL_INTENT_JUDGE_USE_LLM

    if not SQL_INTENT_JUDGE_ENABLED:
        return {"is_intent_match": True, "source": "disabled"}

    if use_heuristic:
        hit = _heuristic_intent_check(
            question,
            sql,
            entity_hit_tables=entity_hit_tables,
            extracted_entities=extracted_entities,
            entity_table_candidates=entity_table_candidates,
            skip_where_entities=skip_where_entities,
            entity_corrections=entity_corrections,
        )
        if hit:
            return hit
        # Clean heuristics: skip LLM unless aggregation risk / empty-hit entities.
        if not use_llm or not _needs_semantic_intent_llm(
            question,
            sql,
            extracted_entities=extracted_entities,
            entity_hit_tables=entity_hit_tables,
            entity_table_candidates=entity_table_candidates,
        ):
            try:
                from jev_trace import trace_stdout

                trace_stdout("Data Auditor: heuristic clean — skip Intent LLM")
            except Exception:  # noqa: BLE001
                pass
            return {"is_intent_match": True, "source": "heuristic_pass"}

    if not use_llm:
        return {"is_intent_match": True, "source": "heuristic_pass"}

    try:
        from jev_trace import trace_stdout

        trace_stdout("Data Auditor: semantic LLM audit…")
    except Exception:  # noqa: BLE001
        pass

    from API_unified import SQL_INTENT_JUDGE_LLM_TIMEOUT_S
    from network_wall import AgentTurnTimeout, run_wall_bounded

    prompt = _build_semantic_audit_prompt(
        question, sql, schema, extracted_entities=extracted_entities
    )
    try:
        raw = run_wall_bounded(lambda: _run_intent_llm(prompt), timeout_s=SQL_INTENT_JUDGE_LLM_TIMEOUT_S)
    except AgentTurnTimeout:
        # Re-check heuristics; if clean, ALLOW (schema COUNT/GROUP BY must not stall).
        try:
            from jev_trace import trace_stdout

            trace_stdout("Intent judge: semantic timeout — heuristic allow-if-clean")
        except Exception:  # noqa: BLE001
            pass
        hit = _heuristic_intent_check(
            question,
            sql,
            entity_hit_tables=entity_hit_tables,
            extracted_entities=extracted_entities,
            skip_where_entities=skip_where_entities,
        )
        if hit:
            return hit
        return {
            "is_intent_match": True,
            "source": "llm_timeout_heuristic_pass",
        }

    parsed = _parse_verdict_json(str(raw or ""))
    if parsed is None:
        try:
            from jev_trace import trace_stdout

            trace_stdout("Intent judge: semantic parse miss — heuristic fallback")
        except Exception:  # noqa: BLE001
            pass
        hit = _heuristic_intent_check(
            question,
            sql,
            entity_hit_tables=entity_hit_tables,
            extracted_entities=extracted_entities,
            skip_where_entities=skip_where_entities,
        )
        if hit:
            return hit
        # Benign parse miss with clean heuristics: allow (avoid repair storms).
        return {"is_intent_match": True, "source": "llm_parse_pass_open"}
    if not parsed.get("is_intent_match"):
        if not parsed.get("explanation"):
            parsed["explanation"] = "SQL does not fully match the user's intent."
        if not parsed.get("fix_instruction"):
            parsed["fix_instruction"] = (
                "Rewrite sql_query so filters and aggregation match the question."
            )
    return parsed


def format_intent_repair_prompt(verdict: dict[str, Any], sql: str) -> str:
    """Feedback-bus reason string passed to guided Repair."""
    exp = str(
        verdict.get("explanation")
        or verdict.get("reason")
        or "SQL does not answer the question."
    ).strip()
    fix = str(verdict.get("fix_instruction") or "").strip()
    if fix and fix.lower() not in exp.lower():
        return f"{exp} Required fix: {fix}"
    return exp or "Missing filter or aggregation does not match the question."


def audit_answer_covers_db_rows(
    *,
    question: str,
    answer: str,
    result_payload: str,
) -> dict[str, Any]:
    """
    JEV S13 grounding + Format Auditor.
    Rejects: dropped rows, missing asked fields, leaked unasked columns,
    or collapse to a single number.
    """
    from answer_template import (
        _parse_rows,
        answer_covers_all_rows,
        insight_missing_row_text,
        select_output_columns,
    )
    from format_auditor import audit_answer_format

    rows = _parse_rows(result_payload) or []
    row_count = len(rows)
    columns = list(rows[0].keys()) if rows else []
    fmt = audit_answer_format(
        question=question,
        answer=answer,
        result_payload=result_payload,
        use_llm=False,
    )
    row_ok = answer_covers_all_rows(answer, result_payload) and not insight_missing_row_text(
        answer, result_payload, question=question
    )
    ok = row_ok and bool(fmt.get("is_valid"))
    requested = list(fmt.get("requested_columns") or select_output_columns(question, columns))
    missing_cols = list(fmt.get("missing_fields") or [])
    extra_cols = list(fmt.get("extra_fields") or [])
    if ok:
        return {
            "is_valid": True,
            "reason": fmt.get("reason")
            or f"Answer covers {row_count} DB row(s) and asked fields only.",
            "row_count": row_count,
            "columns": columns,
            "requested_columns": requested,
            "source": "s13_format_auditor",
        }
    q = (question or "").strip()
    miss = ", ".join(missing_cols) if missing_cols else (
        "row labels" if not row_ok else "—"
    )
    extra = ", ".join(extra_cols) if extra_cols else "—"
    return {
        "is_valid": False,
        "reason": (
            f"User asked: {q}. Columns: {columns}. "
            f"Missing: {miss}. Extra (not asked): {extra}. "
            "Format must match the question."
        ),
        "row_count": row_count,
        "columns": columns,
        "requested_columns": requested,
        "missing_columns": missing_cols,
        "extra_columns": extra_cols,
        "fix_instruction": (
            "Re-run format_dynamic_answer with only asked columns "
            f"({', '.join(requested) or 'result keys'}); drop unasked fields."
        ),
        "source": "s13_format_auditor",
    }

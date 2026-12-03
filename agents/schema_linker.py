"""Single dataset decision — USE / CLARIFY / OUT_OF_SCOPE / DOCS_OR_OOS."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from integrations.knowledge import Knowledge, cosine, strip_guess
from core.normalize import norm_key, norm_text, phrase_in, singular
from core.trace import get_trace

DecisionKind = Literal["USE", "CLARIFY", "OUT_OF_SCOPE", "DOCS_OR_OOS", "DOCS"]


@dataclass
class DatasetDecision:
    kind: DecisionKind
    dataset: str | None = None
    options: list[dict[str, Any]] | None = None
    term: str | None = None
    scores: list[tuple[str, float]] | None = None
    stripped_question: str | None = None
    docs_score: float | None = None


def dataset_aliases(kb: Knowledge, ds_id: str) -> list[str]:
    """Aliases = datasets.yaml aliases + id + name only. Never table names."""
    d = kb.dataset_by_id(ds_id) or {}
    out: list[str] = []
    for a in d.get("aliases") or []:
        out.append(str(a))
    out.extend([str(d.get("id") or ""), str(d.get("name") or "")])
    seen: set[str] = set()
    uniq: list[str] = []
    for a in out:
        al = a.strip()
        if len(al) < 2:
            continue
        key = norm_key(al)
        if not key or key in seen:
            continue
        seen.add(key)
        uniq.append(al)
    return uniq


def strip_dataset_name_tokens(kb: Knowledge, question: str) -> str:
    q = question or ""
    aliases: list[str] = []
    for d in kb.dataset_list():
        if kb.is_internal(d["id"]):
            continue
        dataset_names = dataset_aliases(kb, d["id"])
        aliases.extend(dataset_names)
        aliases.extend(
            part.strip()
            for name in dataset_names
            for part in re.split(r"\s*/\s*", name)
            if part.strip()
        )
    aliases.sort(key=len, reverse=True)
    out = q
    for a in aliases:
        if len(a) < 4:
            continue
        out = re.sub(rf"\b{re.escape(a)}\b", " ", out, flags=re.I)
    return " ".join(out.split())


def _out_of_scope_mentioned(kb: Knowledge, question: str) -> bool:
    qn = norm_text(question)
    active_metadata = [
        segment
        for segments in kb.active_metadata_segments().values()
        for segment in segments
    ]
    # Keep phrase matches inside each segment while avoiding a scan of every segment per candidate.
    active_metadata_text = "\0".join(f" {segment} " for segment in active_metadata)
    in_scope = {
        norm_text(str(t.get("name") or ""))
        for d in kb.dataset_list()
        if not kb.is_internal(d["id"])
        for t in kb.tables_for_dataset(d["id"])
    }
    in_scope |= {
        norm_text(f"{t.get('schema')}.{t.get('name')}")
        for d in kb.dataset_list()
        if not kb.is_internal(d["id"])
        for t in kb.tables_for_dataset(d["id"])
    }
    in_scope |= {
        norm_text(column)
        for d in kb.dataset_list()
        if not kb.is_internal(d["id"])
        for t in kb.tables_for_dataset(d["id"])
        for column in kb.columns_for_table(str(t.get("schema") or ""), str(t.get("name") or ""))
    }
    names: list[str] = []
    for d in kb.dataset_list():
        if kb.is_internal(d["id"]):
            names += [str(a) for a in (d.get("aliases") or [])]
            names += [str(t.get("name") or "") for t in (d.get("tables") or [])]
        for fam in d.get("clone_families") or []:
            names += [str(x).split(" (")[0] for x in (fam.get("excluded") or [])]
    for t in kb.datasets.get("out_of_scope_tables") or []:
        names.append(str(t.get("name") if isinstance(t, dict) else t))
    for n in names:
        for cand in (n, n.split(".")[-1]):
            p = norm_text(cand)
            if (
                len(p.split()) >= 2
                and f" {p} " not in active_metadata_text
                and not any(
                    s == p or s.endswith(" " + p) or p.endswith(" " + s)
                    for s in in_scope
                )
                and phrase_in(qn, p)
            ):
                return True
    return False


def _named_dataset(kb: Knowledge, question: str) -> str | None:
    qn = norm_text(question)
    qn_singular = " ".join(singular(w) for w in qn.split())
    # 1) explicit aliases from datasets.yaml (curated data) - longest unique phrase wins
    alias_owner: dict[str, set[str]] = {}
    for d in kb.dataset_list():
        if kb.is_internal(d["id"]):
            continue
        for a in list(d.get("aliases") or []) + [d.get("id") or "", d.get("name") or ""]:
            p = norm_text(str(a))
            if p:
                alias_owner.setdefault(p, set()).add(d["id"])
                p_singular = " ".join(singular(w) for w in p.split())
                alias_owner.setdefault(p_singular, set()).add(d["id"])
    hits = [
        (len(p), next(iter(o)))
        for p, o in alias_owner.items()
        if len(o) == 1 and phrase_in(qn_singular, p)
    ]
    if hits:
        hits.sort(reverse=True)
        winners = {ds for n, ds in hits if n == hits[0][0]}
        return winners.pop() if len(winners) == 1 else None
    # 2) words owned by exactly one dataset (id segments + its own table-name words),
    #    never glossary/measure words ("sales", "stock", "revenue" must lead to CLARIFY)
    gl = {singular(w) for t in (kb.glossary.get("terms") or {}) for w in norm_text(t).split()}
    owner: dict[str, set[str]] = {}
    for d in kb.dataset_list():
        if kb.is_internal(d["id"]):
            continue
        words_d = set(norm_text(d["id"]).split())
        for t in kb.tables_for_dataset(d["id"]):
            words_d |= set(norm_text(str(t.get("name") or "")).split())
        for w in words_d:
            owner.setdefault(singular(w), set()).add(d["id"])
    q_words = {singular(w) for w in qn.split()}
    found = {next(iter(o)) for w, o in owner.items()
             if len(w) >= 3 and len(o) == 1 and w not in gl and w in q_words}
    return found.pop() if len(found) == 1 else None


def _glossary_terms_in_question(kb: Knowledge, question: str) -> list[str]:
    q = (question or "").lower()
    terms = []
    for term in (kb.glossary.get("terms") or {}):
        if len(term) < 3:
            continue
        if re.search(rf"\b{re.escape(term)}\b", q):
            terms.append(term)
    terms.sort(key=len, reverse=True)
    return terms


def _option_label(kb: Knowledge, ds_id: str, term: str, cand: dict[str, Any] | None) -> str:
    d = kb.dataset_by_id(ds_id) or {}
    if cand:
        meaning = strip_guess(str(cand.get("meaning") or ""))
        tc = cand.get("table_column") or ""
        unit = cand.get("unit") or kb.known_unit(ds_id, str(tc)) or ""
        unit_s = f" · {unit}" if unit else ""
        return f"{d.get('name') or ds_id} · {tc}{unit_s} · {meaning}"
    desc = strip_guess(str(d.get("description") or d.get("name") or ds_id))
    return f"{d.get('name') or ds_id} · {desc}"


def _measure_cands_for_term(kb: Knowledge, term: str) -> list[dict[str, Any]]:
    return [
        c
        for c in kb.glossary_candidates(term)
        if c.get("dataset")
        and not kb.is_internal(str(c["dataset"]))
        and (c.get("kind") or "measure") == "measure"
    ]


_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], 1)}
_MONTHS.update({k[:3]: v for k, v in list(_MONTHS.items())})
_CAT_STOP = {"what", "which", "when", "where", "many", "much", "total", "number", "count", "between", "during",
             "from", "with", "that", "this", "there", "were", "have", "show", "list", "give", "each", "per"}


def question_window(question: str) -> tuple[str, str] | None:
    """The date range a question asks about ('in 2023', 'between May 2024 and October 2024'), as ISO
    strings, or None. Months without a year take the nearest year mentioned."""
    import calendar

    q = (question or "").lower()
    years = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", q)]
    if not years:
        return None
    points: list[tuple[int, int]] = []
    for m in re.finditer(r"\b(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\w*\.?\s*(?:,\s*)?(19\d{2}|20\d{2})?", q):
        month = _MONTHS[m.group(1)]
        year = int(m.group(2)) if m.group(2) else None
        points.append((year or 0, month))
    if points:
        filled = []
        for y, mo in points:
            filled.append((y or min(years, key=lambda yy: 0), mo))
        start_y, start_m = min(filled)
        end_y, end_m = max(filled)
        last = calendar.monthrange(end_y, end_m)[1]
        return f"{start_y:04d}-{start_m:02d}-01", f"{end_y:04d}-{end_m:02d}-{last:02d}"
    return f"{min(years):04d}-01-01", f"{max(years):04d}-12-31"


def _date_fit(profile: dict[str, Any], window: tuple[str, str] | None) -> bool | None:
    """True/False when the table's profiled date range overlaps the asked window; None when unknown."""
    if window is None:
        return None
    known = False
    for c in profile.get("columns") or []:
        lo, hi = c.get("min"), c.get("max")
        if not (isinstance(lo, str) and isinstance(hi, str) and re.match(r"\d{4}-\d{2}-\d{2}", lo)
                and re.match(r"\d{4}-\d{2}-\d{2}", hi)):
            continue
        known = True
        if lo[:10] <= window[1] and hi[:10] >= window[0]:
            return True
    return False if known else None


def _col_words(name: str) -> set[str]:
    parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", name or "").replace("_", " ").lower().split()
    return {p for p in parts if len(p) >= 4}


def catalog_match(kb: Knowledge, question: str) -> str | None:
    """Schema linking from the live catalog, used when the question names a table's entity.

    For every table whose name matches a noun in the question ("customers", "orders"), score it by the
    question words its columns match ("joined" ~ join_date) and by whether its profiled dates cover the
    asked period. A table must have at least one of those two supports; a name match alone does not
    decide. Tables whose dates are known and do not overlap the period are dropped. Returns the
    dataset only when exactly one dataset has the best table; otherwise None (the other signals decide).
    Generic: only table/column names and profiled min/max dates are used."""
    words = {singular(w) for w in norm_text(question).split()}
    content = {w for w in re.findall(r"[a-z]{4,}", (question or "").lower()) if w not in _CAT_STOP}
    window = question_window(question)
    prof_by = {f"{p.get('schema')}.{p.get('name')}".lower(): p for p in kb.profiles}
    best: dict[str, float] = {}
    for ds in kb.dataset_list():
        ds_id = str(ds.get("id") or "")
        if not ds_id or kb.is_internal(ds_id):
            continue
        for t in kb.tables_for_dataset(ds_id):
            parts = [singular(p) for p in norm_text(str(t.get("name") or "")).split()]
            if not parts or parts[-1] not in words or not set(parts[:-1]) <= words:
                continue
            prof = prof_by.get(f"{t['schema']}.{t['name']}".lower()) or {}
            if window and not any(
                re.search(r"(?i)date|time", str(c.get("type") or "")) or re.search(r"(?i)date|time|_at$", str(c.get("name") or ""))
                for c in prof.get("columns") or []
            ):
                continue  # a time-filtered question needs a table with a date column
            fit = _date_fit(prof, window)
            if fit is False:
                continue  # the table's data does not cover the asked period
            cols = [str(c.get("name") or "") for c in prof.get("columns") or []]
            col_hits = sum(
                1 for w in content
                if any(cw == w or (len(cw) >= 4 and (w.startswith(cw) or cw.startswith(w))) for c in cols for cw in _col_words(c))
                and singular(w) not in parts  # the table's own noun is not extra evidence
            )
            support = min(col_hits, 2) + (1.0 if fit else 0.0)
            if support <= 0:
                continue  # a name match alone is weak ("stock" vs a stocks table): let other signals decide
            best[ds_id] = max(best.get(ds_id, 0.0), 2.0 + support)
    if not best:
        return None
    top = max(best.values())
    winners = [d for d, sc in best.items() if sc == top]
    return winners[0] if len(winners) == 1 else None


def decide_dataset(
    kb: Knowledge,
    question: str,
    *,
    session_dataset: str | None = None,
    docs_score: float | None = None,
    semantic_clarify: bool = True,
) -> DatasetDecision:
    tr = get_trace()
    tr.stage_begin("clarify")
    try:
        if session_dataset:
            if kb.is_internal(session_dataset):
                return DatasetDecision(kind="OUT_OF_SCOPE", dataset=session_dataset)
            return DatasetDecision(kind="USE", dataset=session_dataset)

        if _out_of_scope_mentioned(kb, question):
            return DatasetDecision(kind="OUT_OF_SCOPE")

        named = _named_dataset(kb, question)
        if named:
            if kb.is_internal(named):
                return DatasetDecision(kind="OUT_OF_SCOPE", dataset=named)
            return DatasetDecision(kind="USE", dataset=named)

        stripped = strip_dataset_name_tokens(kb, question)
        cat = catalog_match(kb, question)
        if cat:
            tr.mark("catalog_match", dataset=cat)
            return DatasetDecision(kind="USE", dataset=cat, stripped_question=stripped)
        boosts = kb.value_index_hits(stripped)
        uniq_vals = {ds for ds, sc in boosts.items() if sc >= 0.15}
        if len(uniq_vals) == 1:
            return DatasetDecision(
                kind="USE", dataset=next(iter(uniq_vals)), stripped_question=stripped
            )

        if docs_score is None:
            from agents.retriever import docs_hit_score

            docs_score = docs_hit_score(kb, question)
        docs_thr = float(kb.settings.docs_score_threshold or kb.settings.glossary_cosine_threshold)

        terms = _glossary_terms_in_question(kb, question)

        for term in terms:
            cands = _measure_cands_for_term(kb, term)
            if len({str(c["dataset"]) for c in cands}) <= 1:
                continue
            if docs_score is not None and docs_score >= docs_thr:
                break  # document question -> DOCS branch below
            if semantic_clarify:
                q_vec = kb.embed_cached(question)
                vecs = kb.embed([kb.glossary_cand_text(c) for c in cands])
                scored = sorted(
                    (
                        (
                            cosine(q_vec, vecs[i]) if q_vec and vecs[i] else 0.0,
                            str(c["dataset"]),
                            c,
                        )
                        for i, c in enumerate(cands)
                    ),
                    key=lambda x: -x[0],
                )
            else:
                q_terms = {singular(w) for w in norm_text(question).split()}
                scored = []
                for c in cands:
                    c_terms = {
                        singular(w)
                        for w in norm_text(kb.glossary_cand_text(c)).split()
                    }
                    overlap = len(q_terms & c_terms)
                    score = overlap / max(1, len(q_terms | c_terms))
                    scored.append((score, str(c["dataset"]), c))
                scored.sort(key=lambda x: -x[0])
            options, seen_ds = [], set()
            for sim, ds, c in scored:
                if ds in seen_ds:
                    continue
                seen_ds.add(ds)
                options.append({"id": ds, "dataset": ds, "label": _option_label(kb, ds, term, c),
                                "score": round(sim, 4), "table_column": c.get("table_column"),
                                "unit": c.get("unit"), "kind": "measure"})
                if len(options) >= kb.settings.clarify_max_options:
                    break
            return DatasetDecision(kind="CLARIFY", options=options, term=term,
                                   stripped_question=stripped, docs_score=docs_score)

        # Single-dataset glossary bind (any kind) when unambiguous
        for term in terms:
            cands = [
                c
                for c in kb.glossary_candidates(term)
                if c.get("dataset")
                and not kb.is_internal(str(c["dataset"]))
                and c.get("kind") in {None, "measure", "count_entity", "alternative"}
            ]
            ds = {str(c["dataset"]) for c in cands}
            if len(ds) == 1:
                return DatasetDecision(
                    kind="USE",
                    dataset=next(iter(ds)),
                    stripped_question=stripped,
                    docs_score=docs_score,
                )

        metadata_dataset = kb.metadata_dataset_match(question)
        if metadata_dataset:
            return DatasetDecision(
                kind="USE",
                dataset=metadata_dataset,
                stripped_question=stripped,
                docs_score=docs_score,
            )

        if docs_score is not None and docs_score >= docs_thr:
            return DatasetDecision(
                kind="DOCS", stripped_question=stripped, docs_score=docs_score
            )

        return DatasetDecision(
            kind="DOCS_OR_OOS", stripped_question=stripped, docs_score=docs_score
        )
    finally:
        tr.stage_end("clarify")


_GROUP_WORDS = r"(?:per|by|each|across|every)"


def is_grouping_term(question: str, term: str) -> bool:
    """True when the term names the grouping ("employees per department"), not the measure asked for."""
    return bool(re.search(rf"\b{_GROUP_WORDS}\s+(?:\w+\s+)?{re.escape(term.lower())}\b", (question or "").lower()))


def preferred_measures(kb: Knowledge, question: str, dataset_id: str) -> list[dict]:
    out = []
    for term in _glossary_terms_in_question(kb, question):
        if is_grouping_term(question, term):
            continue  # a dimension word must not pull in a measure (department -> Department_Budget)
        for c in kb.glossary_candidates(term):
            if str(c.get("dataset")) == dataset_id:
                row = dict(c); row["term"] = term; row["kind"] = c.get("kind") or "measure"
                out.append(row)
    return out[:12]


_COUNT_CUE = re.compile(r"(?i)\b(how many|number of|count|headcount)\b")
_HEAD_RE = re.compile(r"(?i)^\s*(?:(?:show|list|give|get|what are|what is)\s+)?(?:me\s+)?(?:the\s+)?(?:total\s+)?"
                      r"([a-z][\w\s]*?)\s+(?:per|by|in each|for each|across)\b")


def counts_entity(question: str, ents: list[str], prefs: list[dict]) -> str | None:
    """The entity table the question asks to count, if it is a count question with no measure.

    'How many employees …', 'Number of orders by …', 'Employees per department' -> the entity table."""
    if len(ents) != 1 or prefs:
        return None
    if _COUNT_CUE.search(question or ""):
        return ents[0]
    m = _HEAD_RE.match(question or "")
    if not m:
        return None
    entity_word = singular(norm_text(ents[0].split(".", 1)[1]).split()[-1])
    head = {singular(w) for w in norm_text(m.group(1)).split()}
    return ents[0] if entity_word in head else None


def entity_tables(kb: Knowledge, question: str, dataset_id: str) -> list[str]:
    """Tables whose (singular) name words all appear in the question.
    'Dupont orders' -> Orders, not Distributor_Orders. 'UBO entities' -> ubo_entities."""
    words = {singular(w) for w in norm_text(question).split()}
    out = []
    table_parts: dict[str, list[str]] = {}
    for t in kb.tables_for_dataset(dataset_id):
        parts = [singular(p) for p in norm_text(str(t.get("name") or "")).split()]
        table_parts[f"{t['schema']}.{t['name']}"] = parts
        if parts and parts[-1] in words and set(parts[:-1]) <= words:
            out.append(f"{t['schema']}.{t['name']}")
    focus_stopwords = {
        "a", "an", "are", "across", "by", "count", "do", "does", "exist",
        "exists", "for", "how", "in", "is", "many", "much", "number", "of",
        "on", "the", "there", "to", "total", "what", "which",
    }
    focus_words = [singular(w) for w in norm_text(question).split() if singular(w) not in focus_stopwords]
    if focus_words:
        focused = [
            table for table in out
            if table_parts.get(table) and table_parts[table][-1] == focus_words[-1]
        ]
        if focused:
            return focused
    return out


def to_link_result(kb: Knowledge, question: str, decision: DatasetDecision):
    """DatasetDecision -> the typed LinkResult the gatekeeper reads."""
    from core.models import LinkResult

    return LinkResult(
        kind=decision.kind,
        dataset=decision.dataset,
        term=decision.term,
        options=list(decision.options or []),
        stripped_question=decision.stripped_question or strip_dataset_name_tokens(kb, question),
        named_dataset=_named_dataset(kb, question),
    )


def link_schema(kb: Knowledge, question: str, *, session_dataset: str | None, docs_score: float | None):
    """Schema linking: map the question onto the live catalog with code only (no LLM call).

    docs_score=None is the pre-flight pass (documents not consulted yet, no semantic clarify);
    the final pass gets the retriever's score so document-only questions are not forced into SQL.
    """
    decision = decide_dataset(
        kb, question, session_dataset=session_dataset,
        docs_score=0.0 if docs_score is None else docs_score,
        semantic_clarify=docs_score is not None,
    )
    return to_link_result(kb, question, decision)
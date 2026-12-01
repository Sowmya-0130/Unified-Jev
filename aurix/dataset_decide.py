"""Single dataset decision — USE / CLARIFY / OUT_OF_SCOPE / DOCS_OR_OOS."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from aurix.knowledge import Knowledge, cosine, strip_guess
from aurix.normalize import norm_key, norm_text, phrase_in, singular
from aurix.trace import get_trace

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
        boosts = kb.value_index_hits(stripped)
        uniq_vals = {ds for ds, sc in boosts.items() if sc >= 0.15}
        if len(uniq_vals) == 1:
            return DatasetDecision(
                kind="USE", dataset=next(iter(uniq_vals)), stripped_question=stripped
            )

        if docs_score is None:
            from aurix.docs_agent import docs_hit_score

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


def preferred_measures(kb: Knowledge, question: str, dataset_id: str) -> list[dict]:
    out = []
    for term in _glossary_terms_in_question(kb, question):
        for c in kb.glossary_candidates(term):
            if str(c.get("dataset")) == dataset_id:
                row = dict(c); row["term"] = term; row["kind"] = c.get("kind") or "measure"
                out.append(row)
    return out[:12]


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

"""Glossary + embeddings → clarify only when truly ambiguous."""
from __future__ import annotations

import re
from typing import Any

from aurix.knowledge import Knowledge, cosine, strip_guess
from aurix.trace import get_trace


def _lexical(q: str, meaning: str) -> float:
    qt = set(re.findall(r"[a-z0-9_]+", (q or "").lower()))
    mt = set(re.findall(r"[a-z0-9_]+", (meaning or "").lower()))
    if not qt or not mt:
        return 0.0
    return len(qt & mt) / max(1, len(qt))


def glossary_terms_in_question(kb: Knowledge, question: str) -> list[str]:
    """Any glossary term present in the question (ambiguous or not), longer first."""
    q = (question or "").lower()
    terms = []
    for term in (kb.glossary.get("terms") or {}):
        if len(term) < 3:
            continue
        if re.search(rf"\b{re.escape(term)}\b", q):
            terms.append(term)
    terms.sort(key=len, reverse=True)
    return terms


def build_clarify_options(
    kb: Knowledge,
    question: str,
    term: str,
    *,
    max_options: int = 5,
) -> list[dict[str, Any]]:
    """Rank candidates by meaning similarity to the full question."""
    cands = [
        c
        for c in kb.glossary_candidates(term)
        if c.get("dataset") and not kb.is_internal(str(c["dataset"]))
    ]
    if len({c.get("dataset") for c in cands}) <= 1:
        return []

    texts = [
        f"{c.get('table_column')}: {strip_guess(str(c.get('meaning') or ''))}"
        for c in cands
    ]
    q_vecs = kb.embed([question])
    c_vecs = kb.embed(texts) if q_vecs else []
    scored: list[tuple[float, dict[str, Any]]] = []
    for i, c in enumerate(cands):
        if q_vecs and c_vecs and i < len(c_vecs) and c_vecs[i]:
            sim = cosine(q_vecs[0], c_vecs[i])
        else:
            sim = _lexical(question, str(c.get("meaning") or "") + " " + str(c.get("table_column") or ""))
        scored.append((sim, c))
    scored.sort(key=lambda x: -x[0])

    seen: set[str] = set()
    options: list[dict[str, Any]] = []
    for sim, c in scored:
        ds = str(c["dataset"])
        if ds in seen:
            continue
        seen.add(ds)
        unit = kb.known_unit(ds, str(c.get("table_column") or "")) or ""
        meaning = strip_guess(str(c.get("meaning") or ""))
        unit_part = f" · {unit}" if unit else ""
        label = f"{c.get('dataset_name') or ds} · {c.get('table_column')}{unit_part} · {meaning}"
        options.append(
            {
                "id": ds,
                "dataset": ds,
                "label": label,
                "table_column": c.get("table_column"),
                "unit": unit or None,
                "score": round(sim, 4),
            }
        )
        if len(options) >= max_options:
            break
    get_trace().mark("clarify_options", term=term, n=len(options))
    return options


def needs_clarify(
    kb: Knowledge,
    question: str,
    *,
    session_dataset: str | None,
) -> tuple[str, list[dict[str, Any]]] | None:
    """Clarify ONLY when a glossary term is present AND no single dataset is indicated."""
    tr = get_trace()
    tr.stage_begin("clarify")
    try:
        if session_dataset:
            return None
        terms = glossary_terms_in_question(kb, question)
        if not terms:
            # No glossary term → never clarify
            return None
        # Prefer ambiguous multi-dataset terms; else still allow if multi-cand after resolve fails
        amb = kb.ambiguous_terms(question)
        term = amb[0] if amb else terms[0]
        resolved = kb.resolve_dataset(question, session_dataset=None)
        if resolved:
            tr.mark("clarify_skipped_resolved", dataset=resolved, term=term)
            return None
        opts = build_clarify_options(kb, question, term, max_options=kb.settings.clarify_max_options)
        if len(opts) <= 1:
            return None
        return term, opts
    finally:
        tr.stage_end("clarify")

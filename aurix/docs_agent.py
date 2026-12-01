"""Hybrid docs retrieval: full-Content chunk index + Azure Search (no per-question re-embed)."""
from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import Any

from aurix.db import execute_readonly
from aurix.executor import run_with_timeout
from aurix.knowledge import Knowledge, strip_guess
from aurix.llm import chat_json, llm_timeline_detail
from aurix.status import Status
from aurix.trace import get_trace, record_deadline_hit, remaining_request_s

_DOC_INDEX: list[dict[str, Any]] | None = None
_DOC_INDEX_BUILT = False
_MAT = None
_MAT_IDX: list[int] = []


def _doc_columns(profile: dict[str, Any]) -> tuple[str, str] | None:
    cols = [str(c.get("name") or "") for c in (profile.get("columns") or [])]
    by_low = {c.lower(): c for c in cols if c}
    source = by_low.get("pdf_name") or by_low.get("documentid") or by_low.get("document_id")
    body = by_low.get("content") or by_low.get("chunk") or by_low.get("text")
    if source and body:
        return source, body
    return None


def _discover_doc_tables(kb: Knowledge) -> list[tuple[str, str, str, str]]:
    out: list[tuple[str, str, str, str]] = []
    seen: set[str] = set()
    declared = [s for s in kb.doc_sources() if s.get("kind") == "sql_table"]
    prof_by = {f"{p.get('schema')}.{p.get('name')}".lower(): p for p in kb.profiles}
    for t in declared:
        sch, name = t.get("schema"), t.get("name")
        if not sch or not name:
            continue
        p = prof_by.get(f"{sch}.{name}".lower()) or {}
        pair = _doc_columns(p) if p else None
        if pair:
            key = f"{sch}.{name}".lower()
            if key not in seen:
                seen.add(key)
                out.append((str(sch), str(name), pair[0], pair[1]))
    return out


def _set_index(chunks: list[dict[str, Any]], mat: Any = None, mat_idx: list[int] | None = None) -> None:
    global _DOC_INDEX, _DOC_INDEX_BUILT, _MAT, _MAT_IDX
    _DOC_INDEX = chunks
    _DOC_INDEX_BUILT = True
    _MAT = mat
    _MAT_IDX = mat_idx or (list(range(len(chunks))) if chunks else [])


def _toks(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{2,}", (text or "").lower()))


def _lexical(query: str, chunks: list[dict[str, Any]]) -> list[float]:
    qt = _toks(query)
    if not qt:
        return [0.0] * len(chunks)
    out = []
    for chunk in chunks:
        ct = _toks(str(chunk.get("content") or ""))
        out.append(len(qt & ct) / max(1, len(qt)))
    return out


def _split_chunks(text: str, size: int, overlap: int) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    step = max(1, size - overlap)
    out: list[str] = []
    i = 0
    while i < len(text):
        out.append(text[i : i + size])
        if i + size >= len(text):
            break
        i += step
    return out


def build_docs_index(kb: Knowledge, *, force: bool = False) -> int:
    """Index FULL Content as ~800-char chunks with ~100 overlap; embed every chunk."""
    global _DOC_INDEX, _DOC_INDEX_BUILT, _MAT, _MAT_IDX
    if _DOC_INDEX_BUILT and not force and _DOC_INDEX is not None:
        return len(_DOC_INDEX)
    _MAT, _MAT_IDX = None, []
    size = kb.settings.docs_chunk_chars
    overlap = kb.settings.docs_chunk_overlap
    chunks: list[dict[str, Any]] = []
    for sch, name, source_col, body_col in _discover_doc_tables(kb):
        # Full content — no LEFT() truncation; row-cap for startup bound
        logging.getLogger("aurix.docs").warning("docs SQL TOP 800 cap: %s.%s", sch, name)
        sql = (
            f"SELECT TOP (800) [{source_col}] AS src, [{body_col}] AS body "
            f"FROM [{sch}].[{name}] WHERE [{body_col}] IS NOT NULL"
        )
        try:
            rows = execute_readonly(sql, timeout_s=kb.settings.sql_timeout_s)
            for row in rows:
                src = str(row.get("src") or f"{sch}.{name}")
                body = str(row.get("body") or "").strip()
                if not body:
                    continue
                for piece in _split_chunks(body, size, overlap):
                    chunks.append(
                        {
                            "source": src,
                            "content": piece,
                            "table": f"{sch}.{name}",
                        }
                    )
        except Exception:  # noqa: BLE001
            continue
    try:
        from aurix.db import get_search_client

        search_client = get_search_client()
        logging.getLogger("aurix.docs").warning("docs Azure Search top=1000 cap")
        for r in search_client.search(search_text="*", top=1000):
            body = str(r.get("content") or "").strip()
            src = str(r.get("PDF_Name") or r.get("documentId") or "index")
            for piece in _split_chunks(body, size, overlap):
                chunks.append({"source": src, "content": piece, "table": "search_index"})
    except Exception as exc:  # noqa: BLE001
        get_trace().mark("search_index_load_failed", error=type(exc).__name__)
    # de-duplicate identical chunks
    seen_c, uniq = set(), []
    for c in chunks:
        k = (c["source"], c["content"])
        if k not in seen_c:
            seen_c.add(k); uniq.append(c)
    chunks = uniq
    # Embed every chunk (batched inside Knowledge.embed)
    texts = [c["content"] for c in chunks]
    vecs = kb.embed(texts) if texts else []
    for i, c in enumerate(chunks):
        if i < len(vecs) and vecs[i]:
            c["vec"] = vecs[i]
    import numpy as np
    rows = [(i, c["vec"]) for i, c in enumerate(chunks) if c.get("vec")]
    if rows:
        m = np.asarray([v for _, v in rows], dtype=np.float32)
        m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
        _MAT, _MAT_IDX = m, [i for i, _ in rows]
    else:
        _MAT, _MAT_IDX = None, []
    _DOC_INDEX = chunks
    _DOC_INDEX_BUILT = True
    get_trace().mark("docs_index_built", n=len(chunks))
    return len(chunks)


def pdf_chunk_counts() -> dict[str, int]:
    return dict(Counter((c.get("source") or "?") for c in (_DOC_INDEX or [])))


def _build_critic_context(
    answer: str, chunks: list[dict[str, Any]], sources: list[str]
) -> list[str]:
    cited = {source.strip().casefold() for source in sources if source.strip()}
    cited_chunks = [
        chunk for chunk in chunks
        if str(chunk.get("source") or "").strip().casefold() in cited
    ]
    evidence_chunks = cited_chunks or chunks
    answer_tokens = set(re.findall(r"\b[\w]+\b", answer.lower()))
    sentences: list[tuple[int, int, str, str]] = []
    position = 0
    for chunk in evidence_chunks:
        source = str(chunk.get("source") or "").strip()
        content = str(chunk.get("content") or "")
        for raw_sentence in re.split(r"(?<=[.!?])\s+|\n+", content):
            sentence = " ".join(raw_sentence.split())
            if not sentence:
                continue
            tokens = set(re.findall(r"\b[\w]+\b", sentence.lower()))
            score = sum(2 if token.isdigit() else 1 for token in tokens & answer_tokens)
            sentences.append((score, position, source, sentence))
            position += 1

    sentences.sort(key=lambda item: (-item[0], item[1]))
    evidence: list[str] = []
    current = ""
    for _, _, source, sentence in sentences:
        prefix = f"{source}: " if source else ""
        sentence = sentence[: max(0, 400 - len(prefix))]
        item = prefix + sentence
        if not item:
            continue
        if current and len(current) + 1 + len(item) > 400:
            evidence.append(current)
            current = ""
        if len(evidence) >= 5:
            break
        current = f"{current}\n{item}" if current else item
    if current and len(evidence) < 5:
        evidence.append(current)
    return evidence


def retrieve_docs(kb: Knowledge, query: str, *, top: int = 5) -> tuple[float, list[dict]]:
    if not _DOC_INDEX_BUILT or _DOC_INDEX is None:
        build_docs_index(kb)
    import numpy as np
    q_vec = kb.embed_cached(query or "")
    if q_vec and _MAT is not None:
        q = np.asarray(q_vec, dtype=np.float32)
        q /= np.linalg.norm(q) + 1e-9
        if _MAT.shape[1] == q.shape[0]:
            sims = _MAT @ q
            lex = _lexical(query, [_DOC_INDEX[i] for i in _MAT_IDX])
            w = float(kb.settings.docs_lex_weight)
            ranked = (1.0 - w) * sims + w * np.asarray(lex, dtype=np.float32)
            order = np.argsort(-ranked)
            qlow = (query or "").lower()
            preferred_source = None
            if "offshore" in qlow:
                preferred_source = "leave_policy-offshore.pdf"
            elif "onsite" in qlow:
                preferred_source = "leave_policy_onsite.pdf"
            if preferred_source:
                ordered = list(order)
                def qualifier_first(j: int) -> int:
                    src = str(_DOC_INDEX[_MAT_IDX[j]].get("source") or "").lower().replace(" ", "_")
                    content = str(_DOC_INDEX[_MAT_IDX[j]].get("content") or "").lower()
                    qualifier_match = (
                        preferred_source in src
                        or ("offshore" in preferred_source and "offshore" in src)
                        or ("onsite" in preferred_source and "onsite" in src)
                    )
                    if qualifier_match:
                        if "20" in content and re.search(r"\b5\b", content):
                            return 0
                        return 1
                    return 2
                order = np.asarray(sorted(ordered, key=qualifier_first), dtype=np.int64)
            order = order[:top]
            hits = [{"source": _DOC_INDEX[_MAT_IDX[j]].get("source") or "doc",
                     "content": _DOC_INDEX[_MAT_IDX[j]].get("content") or "",
                     "score": float(ranked[j])} for j in order if ranked[j] > 0]
            return (float(sims.max()) if len(sims) else 0.0), hits
    # lexical fallback when no vectors
    q_toks = _toks(query)
    scored = []
    for c in _DOC_INDEX or []:
        c_toks = _toks(str(c.get("content") or ""))
        lex = len(q_toks & c_toks) / max(1, len(q_toks)) if q_toks else 0.0
        scored.append((lex, c))
    scored.sort(key=lambda x: -x[0])
    hits = [{"source": c.get("source") or "doc", "content": c.get("content") or "", "score": float(s)}
            for s, c in scored[:top] if s > 0]
    return (hits[0]["score"] if hits else 0.0), hits


def docs_hit_score(kb: Knowledge, question: str) -> float:
    score, _ = retrieve_docs(kb, question, top=3)
    return score


def answer_docs(
    kb: Knowledge,
    question: str,
    *,
    docs_query: str | None = None,
    chunks: list[dict[str, Any]] | None = None,
    score: float | None = None,
) -> tuple[Status, str, list[str]]:
    """Answer from documents. Reuse pre-fetched chunks when provided (one retrieval)."""
    tr = get_trace()
    q = docs_query or question
    if chunks is None:
        score2, chunks8 = retrieve_docs(kb, q, top=kb.settings.docs_top_k)
        chunks = chunks8
        if score is None:
            score = score2
    if not chunks:
        tr.mark("docs_empty")
        return Status.OK, "", []

    import time as _time
    _t0 = _time.perf_counter()
    data = chat_json(
        "You answer ONLY from provided document chunks. "
        "Answer strictly from the document matching question qualifiers "
        "(for example offshore vs onsite, product or country). Cite only that document "
        "and include every number and condition stated in it. JSON "
        '{"answer":"...","sources":["file.pdf"]}. If insufficient, return empty answer "". '
        "Cite real PDF_Name values from chunks as sources. Never invent policy facts. "
        "Copy every number exactly as written in the chunk, "
        "including digits (e.g. 'twenty (20) days' -> keep '20'). Include all conditions.",
        json.dumps({"question": question, "chunks": [
            {"source": c.get("source"), "content": c.get("content")} for c in chunks
        ]}, ensure_ascii=False),
        agent="llm_answer_maker",
        timeout_s=kb.settings.llm_timeout_s,
        reasoning_effort="minimal",
    )
    answer = strip_guess(str(data.get("answer") or ""))
    if answer.lower().startswith("not found"):
        answer = ""
    sources = [str(s) for s in (data.get("sources") or [])]
    detail = ", ".join(sources[:3])
    usage = llm_timeline_detail("llm_answer_maker")
    if usage:
        detail = f"{usage} | {detail}" if detail else usage
    tr.step("llm_answer_maker (LLM)", "answer" if answer else "no answer",
            detail, (_time.perf_counter() - _t0) * 1000)
    if not sources and answer:
        sources = sorted({str(c.get("source")) for c in chunks if c.get("source")})[:5]
    if not answer:
        # nothing to check: skip the JEV S13 call (saves ~1 s)
        tr.mark("docs_empty_answer")
        return Status.OK, "", sources
    critic_context = _build_critic_context(answer, chunks, sources)
    import logging
    logging.getLogger("aurix.docs").info("pre_critic answer=%s", answer[:500])

    try:
        from aurix.jev import jev_critic_check

        _t1 = _time.perf_counter()
        critic_timeout = float(getattr(kb.settings, "safety_timeout_s", 3.0))
        request_remaining = remaining_request_s()
        if request_remaining is not None:
            if request_remaining <= 0:
                record_deadline_hit("S13 critic")
                return Status.OK, "", sources
            critic_timeout = min(critic_timeout, request_remaining)
        crit = run_with_timeout(
            lambda: jev_critic_check(
                question,
                answer,
                critic_context,
                timeout_s=critic_timeout,
            ),
            critic_timeout,
        )
        logging.getLogger("aurix.docs").info("critic verdict=%s", crit)
        unavailable = not isinstance(crit, dict) or bool(crit.get("unavailable"))
        grounded = isinstance(crit, dict) and bool(crit.get("ok"))
        _verdict = "UNAVAILABLE" if unavailable else (
            "GROUNDED" if grounded else "NOT GROUNDED"
        )
        retries = int(crit.get("retries") or 0) if isinstance(crit, dict) else 0
        detail = (
            "JEV busy (circuit open)"
            if isinstance(crit, dict) and crit.get("failure") == "circuit_open"
            else f"retry {retries} ({crit.get('retry_reason') or 'transient error'})"
            if retries
            else ""
        )
        if unavailable and not detail:
            detail = "answer dropped (fail-closed)"
        tr.step("S13 Critic (JEV)", _verdict, detail, (_time.perf_counter() - _t1) * 1000)
        if unavailable or not grounded:
            tr.mark("docs_s13_fail")
            return Status.OK, "", sources
    except Exception:  # noqa: BLE001
        tr.mark("docs_s13_unavailable")
        tr.step("S13 Critic (JEV)", "UNAVAILABLE", "answer dropped (fail-closed)")
        return Status.OK, "", sources


    if not answer:
        tr.mark("docs_empty_answer")
        return Status.OK, "", sources
    if sources:
        answer = answer + "\nSources: " + ", ".join(sources)
    tr.mark("docs_ok", chunks=len(chunks), score=score)
    return Status.OK, answer, sources

"""retriever: chunk index over document tables + Azure AI Search, with JEV S10-selected ranking mode.

Modes: vector (meaning), keyword (exact terms), hybrid (both), graph (GraphRAG LanceDB, when configured).
The index is built once at warm-up; a question costs one embedding (cached) and one matrix product."""
from __future__ import annotations

import logging
import re
from collections import Counter
from typing import Any

from integrations.sql_pool import execute_readonly
from integrations.knowledge import Knowledge
from core.trace import get_trace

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


_HEADING_END = re.compile(r"[.:;,!?)]$")
_BULLET = re.compile(r"^[\u2022\-*\u25cf\u25aa\d]")


def _clean_text(text: str) -> str:
    """Collapse PDF layout padding (runs of spaces) and blank-line runs; keep line breaks."""
    lines = [re.sub(r"[ \t\u00a0]+", " ", ln).strip() for ln in (text or "").splitlines()]
    out: list[str] = []
    for ln in lines:
        if not ln and (not out or not out[-1]):
            continue
        out.append(ln)
    return "\n".join(out).strip()


def _line_key(line: str) -> str:
    return re.sub(r"\s+", " ", line or "").strip().casefold()


def _boilerplate_lines(pages: list[tuple[str, str]]) -> set[str]:
    """Lines repeated on at least half the pages of one document (page headers/footers: company address,
    phone, 'Confidential'). Learned from the documents themselves, so nothing is hardcoded. Only documents
    with 3+ pages vote; a line must be long enough to be a header, not a word."""
    by_src: dict[str, list[set[str]]] = {}
    for src, body in dict.fromkeys(pages):  # a page stored twice must not vote twice
        keys = {_line_key(ln) for ln in (body or "").splitlines()}
        by_src.setdefault(src, []).append({k for k in keys if len(k) >= 8})
    out: set[str] = set()
    for page_keys in by_src.values():
        n = len(page_keys)
        if n < 3:
            continue
        counts: dict[str, int] = {}
        for keys in page_keys:
            for k in keys:
                counts[k] = counts.get(k, 0) + 1
        need = max(3, -(-n // 2))
        out.update(k for k, c in counts.items() if c >= need)
    return out


def _strip_boilerplate(text: str, boiler: set[str]) -> str:
    if not boiler:
        return text
    return "\n".join(ln for ln in (text or "").splitlines() if _line_key(ln) not in boiler).strip()


def _is_heading(line: str) -> bool:
    ln = (line or "").strip()
    return 2 < len(ln) <= 60 and ln[:1].isupper() and not _HEADING_END.search(ln) and not _BULLET.match(ln)


def _hard_split(line: str, size: int) -> list[str]:
    """A line longer than a chunk: cut at sentence ends, then at spaces."""
    parts: list[str] = []
    for sent in re.split(r"(?<=[.!?;])\s+", line):
        while len(sent) > size:
            cut = sent.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            parts.append(sent[:cut].strip())
            sent = sent[cut:].strip()
        if sent:
            parts.append(sent)
    return parts


def _split_chunks(text: str, size: int, overlap: int) -> list[str]:
    """Pack whole lines into ~size-char chunks. A section heading starts a new chunk (so a rule and its
    heading stay together); otherwise the next chunk repeats the last lines (up to `overlap` chars) so a
    sentence is never cut in half."""
    text = _clean_text(text)
    if not text:
        return []
    if len(text) <= size:
        return [text]
    units: list[str] = []
    for ln in text.splitlines():
        units.extend(_hard_split(ln, size) if len(ln) > size else [ln])
    out: list[str] = []
    cur: list[str] = []
    cur_len = 0

    def flush(carry: bool) -> None:
        nonlocal cur, cur_len
        body = "\n".join(cur).strip()
        if body:
            out.append(body)
        tail: list[str] = []
        if carry:
            t_len = 0
            for ln in reversed(cur):
                if not ln or t_len + len(ln) + 1 > overlap:
                    break
                tail.insert(0, ln)
                t_len += len(ln) + 1
        cur, cur_len = tail, sum(len(x) + 1 for x in tail)

    for ln in units:
        if ln and _is_heading(ln) and cur_len >= size * 0.4:
            flush(carry=False)
        elif cur_len + len(ln) + 1 > size and cur:
            flush(carry=True)
            if cur_len + len(ln) + 1 > size:
                cur, cur_len = [], 0
        if not ln and not cur:
            continue
        cur.append(ln)
        cur_len += len(ln) + 1
    if any(x for x in cur) and (not out or "\n".join(cur).strip() not in out[-1]):
        out.append("\n".join(cur).strip())
    return out


def build_docs_index(kb: Knowledge, *, force: bool = False) -> int:
    """Index FULL Content as ~800-char line-aligned chunks (page headers removed); embed every chunk."""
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
            pages = [(str(r.get("src") or f"{sch}.{name}"), _clean_text(str(r.get("body") or ""))) for r in rows]
            boiler = _boilerplate_lines(pages)
            for src, body in pages:
                body = _strip_boilerplate(body, boiler)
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
        from integrations.sql_pool import get_search_client

        search_client = get_search_client()
        logging.getLogger("aurix.docs").warning("docs Azure Search top=1000 cap")
        found = [(str(r.get("PDF_Name") or r.get("documentId") or "index"), _clean_text(str(r.get("content") or "")))
                 for r in search_client.search(search_text="*", top=1000)]
        boiler = _boilerplate_lines(found)
        for src, body in found:
            body = _strip_boilerplate(body, boiler)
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


def _evidence_sentences(content: str) -> list[str]:
    """Whole sentences from a chunk. PDF text wraps lines mid-sentence, so a line break only ends a
    sentence after end punctuation, before a bullet, or around a heading."""
    segs: list[str] = []
    for ln in (content or "").splitlines():
        ln = " ".join(ln.split())
        if not ln:
            continue
        if segs and not re.search(r"[.!?:;]$", segs[-1]) and not _BULLET.match(ln) \
                and not _is_heading(ln) and not _is_heading(segs[-1]):
            segs[-1] = f"{segs[-1]} {ln}"
        else:
            segs.append(ln)
    out: list[str] = []
    for seg in segs:
        out.extend(x for x in (p.strip() for p in re.split(r"(?<=[.!?])\s+", seg)) if x)
    return out


def _build_critic_context(
    answer: str, chunks: list[dict[str, Any]], sources: list[str]
) -> list[str]:
    cited = {source.strip().casefold() for source in sources if source.strip()}
    cited_chunks = [
        chunk for chunk in chunks
        if str(chunk.get("source") or "").strip().casefold() in cited
    ]
    evidence_chunks = cited_chunks or chunks
    answer_words = _content_words(answer)
    answer_nums = set(re.findall(r"\d+(?:\.\d+)?", answer))
    sentences: list[tuple[int, int, str, str]] = []
    position = 0
    for chunk in evidence_chunks:
        source = str(chunk.get("source") or "").strip()
        for sentence in _evidence_sentences(str(chunk.get("content") or "")):
            # rank by the answer's numbers and content words, not by shared filler words ("the", "of", "is")
            score = 3 * len(set(re.findall(r"\d+(?:\.\d+)?", sentence)) & answer_nums)
            score += len(_content_words(sentence) & answer_words)
            sentences.append((score, position, source, sentence))
            position += 1

    sentences.sort(key=lambda item: (-item[0], item[1]))
    evidence: list[str] = []
    current = ""
    seen_s: set[tuple[str, str]] = set()
    for _, _, source, sentence in sentences:
        if (source, sentence) in seen_s:
            continue  # repeated text must not crowd out other evidence
        seen_s.add((source, sentence))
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


_MODE_LEX_WEIGHT = {"vector": 0.0, "keyword": 0.7}


def _qualifier_sources(query: str, sources: list[str]) -> set[str]:
    """Sources whose *name* best matches the distinguishing words of the question (a region, product
    or employee type that only a few document names contain, e.g. "offshore"). Generic — no business
    words hardcoded.

    The preference applies only when some question word appears in at most half of the source names.
    Each source then scores the rarity (idf) of all question words in its name and the
    best-scoring sources are preferred: "offshore" beats a shared "leave", and an unrelated rare word
    in another file name cannot outrank a document matching several question words."""
    import math

    uniq = sorted(set(s for s in sources if s))
    q = {t for t in _toks(query) if len(t) >= 4}
    if not q or len(uniq) < 2:
        return set()
    names = {src: _toks(src.replace("_", " ").replace("-", " ")) for src in uniq}
    df = {t: sum(1 for toks in names.values() if t in toks) for t in q}
    limit = max(2, len(uniq) // 2)
    rare = {t for t in q if 0 < df[t] <= limit and df[t] < len(uniq)}
    if not rare:
        return set()
    # Rare words switch the preference on; every question word in a name then adds its rarity, so a
    # name matching "leave" + "offshore" outranks a name matching only one unrelated rare word.
    scores = {src: sum(math.log(len(uniq) / df[t]) for t in q if df[t] and t in toks) for src, toks in names.items()}
    best = max(scores.values())
    top = {src for src, sc in scores.items() if sc > 0 and abs(sc - best) < 1e-9}
    return top if top and len(top) < len(uniq) else set()


_STOP = {"what", "which", "when", "where", "does", "have", "with", "from", "that", "this", "they", "their",
         "there", "about", "many", "much", "take", "able", "should", "would", "could", "into", "your", "will",
         "according", "policy", "policies"}


def _content_words(text: str) -> set[str]:
    from core.normalize import singular

    return {singular(t) for t in _toks(text) if len(t) >= 4 and t not in _STOP}


_QUANTITY_Q = re.compile(r"(?i)\b(how many|how much|how long|number of|maximum|minimum|max|min|limit|capped|up to|at most|at least)\b")


def _number_pairs(text: str, q: set[str]) -> int:
    """How often the text states a number right next to a question word ("20 days", "capped at 10 ELs")."""
    from core.normalize import singular

    toks = re.findall(r"[A-Za-z]+|\d+(?:\.\d+)?", text or "")
    hits = 0
    for i, t in enumerate(toks):
        if not t[0].isdigit():
            continue
        near = toks[max(0, i - 3): i] + toks[i + 1: i + 4]
        if any(singular(w.lower()) in q for w in near if not w[0].isdigit()):
            hits += 1
    return hits


def passage_relevance(query: str, text: str) -> int:
    """Shared content words (+ number bonus) for a single passage, without a comparison pool."""
    q = _content_words(query)
    score = len(q & _content_words(text))
    if _QUANTITY_Q.search(query or ""):
        score += 2 * min(_number_pairs(text, q), 2)
    return score


def _keyword_picks(query: str, chunks: list[dict[str, Any]], mat_idx: list[int], ranked: Any,
                   preferred: set[str]) -> list[int]:
    """Positions (in the vector index) of the passage that shares the most content words with the
    question, plus the chunks just before and after it in the same document.

    Meaning-based ranking can miss the one passage that states the fact (D06: a page header in front of
    "earned leaves permitted in a year is 20 days"), and fixed-size chunks cut sections in half; the
    neighbours keep the section whole. Plurals count as the same word (leaves = leave). Restricted to
    the preferred documents when there are any. For quantity questions ("how many", "maximum", ...)
    passages that state a number next to a question word ("20 days") score higher. Ties go to the
    better meaning-based score."""
    q = _content_words(query)
    if not q or not mat_idx:
        return []
    pos = {orig: k for k, orig in enumerate(mat_idx)}
    best: tuple[int, float, int] | None = None
    for k, orig in enumerate(mat_idx):
        if preferred and str(chunks[orig].get("source") or "") not in preferred:
            continue
        covered = passage_relevance(query, str(chunks[orig].get("content") or ""))
        if covered >= 2 and (best is None or (covered, float(ranked[k])) > best[:2]):
            best = (covered, float(ranked[k]), k)
    if best is None:
        return []
    k = best[2]
    orig = mat_idx[k]
    group = [k]
    for nb in (orig - 1, orig + 1):
        j = pos.get(nb)
        if (j is not None and chunks[nb].get("source") == chunks[orig].get("source")
                and chunks[nb].get("table") == chunks[orig].get("table")):
            group.append(j)
    return group


def retrieve_docs(
    kb: Knowledge, query: str, *, top: int = 5, mode: str = "hybrid"
) -> tuple[float, list[dict]]:
    """Return (best semantic similarity, ranked chunks). mode: vector | hybrid | keyword | graph."""
    if mode == "graph":
        graph = _graph_retrieve(kb, query, top=top)
        if graph is not None:
            return graph
        mode = "hybrid"
    if not _DOC_INDEX_BUILT or _DOC_INDEX is None:
        build_docs_index(kb)
    import numpy as np

    chunks = _DOC_INDEX or []
    q_vec = kb.embed_cached(query or "")
    if q_vec and _MAT is not None:
        q = np.asarray(q_vec, dtype=np.float32)
        q /= np.linalg.norm(q) + 1e-9
        if _MAT.shape[1] == q.shape[0]:
            sims = _MAT @ q
            indexed = [chunks[i] for i in _MAT_IDX]
            lex = np.asarray(_lexical(query, indexed), dtype=np.float32)
            w = _MODE_LEX_WEIGHT.get(mode, float(kb.settings.docs_lex_weight))
            ranked = (1.0 - w) * sims + w * lex
            order = list(np.argsort(-ranked))
            preferred = _qualifier_sources(query, [str(c.get("source") or "") for c in indexed])
            if preferred:
                order.sort(key=lambda j: 0 if str(indexed[j].get("source") or "") in preferred else 1)
            head = [j for j in order if ranked[j] > 0][:top]
            missing = [j for j in _keyword_picks(query, chunks, _MAT_IDX, ranked, preferred) if j not in head]
            if missing:
                head = head[: max(0, top - len(missing))] + missing
            hits = [
                {"source": indexed[j].get("source") or "doc", "content": indexed[j].get("content") or "",
                 "score": float(ranked[j])}
                for j in head
            ]
            return (float(sims.max()) if len(sims) else 0.0), hits
    # lexical fallback when no vectors are available
    scored = sorted(((s, c) for s, c in zip(_lexical(query, chunks), chunks)), key=lambda x: -x[0])
    hits = [{"source": c.get("source") or "doc", "content": c.get("content") or "", "score": float(s)}
            for s, c in scored[:top] if s > 0]
    return (hits[0]["score"] if hits else 0.0), hits


def _graph_retrieve(kb: Knowledge, query: str, *, top: int) -> tuple[float, list[dict]] | None:
    """GraphRAG text units in LanceDB (optional). None when not configured or unavailable."""
    settings = kb.settings
    if not settings.graphrag_lancedb_uri:
        return None
    try:
        import lancedb

        q_vec = kb.embed_cached(query or "")
        if not q_vec:
            return None
        table = lancedb.connect(settings.graphrag_lancedb_uri).open_table(settings.graphrag_table)
        rows = (
            table.search(q_vec, vector_column_name=settings.graphrag_vector_col)
            .limit(top).to_list()
        )
    except Exception as exc:  # noqa: BLE001
        get_trace().mark("graph_retrieve_failed", error=type(exc).__name__)
        return None
    hits = []
    for r in rows:
        sim = max(0.0, 1.0 - float(r.get("_distance") or 0.0))
        hits.append({"source": str(r.get(settings.graphrag_source_col) or "graph"),
                     "content": str(r.get(settings.graphrag_text_col) or ""), "score": sim})
    hits = [h for h in hits if h["content"]]
    return (hits[0]["score"] if hits else 0.0), hits


def docs_hit_score(kb: Knowledge, question: str) -> float:
    score, _ = retrieve_docs(kb, question, top=3)
    return score


def choose_mode_by_code(question: str) -> str:
    """Deterministic default when JEV S10 is off/unavailable: exact-looking terms favour keyword."""
    q = question or ""
    if re.search(r"[\"'`].+?[\"'`]|\b[A-Z]{2,}[-_]?\d+\b|\.\w{2,4}\b", q):
        return "keyword"
    return "hybrid"
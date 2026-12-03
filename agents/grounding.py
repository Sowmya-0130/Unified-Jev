"""Grounding gates.

Documents: code check first (every number and every cited source must exist in the retrieved
passages), then JEV S13 on the evidence sentences. S13 unavailable => not grounded (fail-closed).
"""
from __future__ import annotations

import re
import time
from typing import Any

from agents.answer_format import _nums_in
from agents.retriever import _build_critic_context
from core.models import GroundingVerdict
from core.trace import get_trace
from integrations.jev import get_jev


def code_check(answer: str, chunks: list[dict[str, Any]], sources: list[str]) -> GroundingVerdict:
    corpus = "\n".join(str(c.get("content") or "") for c in chunks)
    corpus_nums = set(_nums_in(corpus))
    # numbers written as words in documents ("twenty (20)") are covered by the digits in brackets
    body = re.sub(r"(?m)^\s*\d+[.)]\s+", "", answer or "")  # list numbering is not a claim
    missing = [n for n in _nums_in(body) if not any(abs(n - c) <= 1e-9 for c in corpus_nums)]
    if missing:
        shown = ", ".join(f"{m:g}" for m in missing[:3])
        return GroundingVerdict(grounded=False, reason=f"number(s) not in passages: {shown}", source="code")
    known = {str(c.get("source") or "").strip().casefold() for c in chunks}
    unknown = [s for s in sources if s.strip() and s.strip().casefold() not in known]
    if unknown:
        return GroundingVerdict(grounded=False, reason=f"cited unknown source: {unknown[0]}", source="code")
    return GroundingVerdict(grounded=True, reason="numbers and sources found in passages", source="code")


async def verify_docs_answer(question: str, answer: str, chunks: list[dict[str, Any]], sources: list[str],
                             *, timeout_s: float, label: str = "S13 Critic (JEV)") -> GroundingVerdict:
    tr = get_trace()
    t0 = time.perf_counter()
    code = code_check(answer, chunks, sources)
    if not code.grounded:
        tr.step(label, "NOT GROUNDED", f"code: {code.reason}", (time.perf_counter() - t0) * 1000)
        return code
    crit = await get_jev().critic(question, answer, _build_critic_context(answer, chunks, sources),
                                  timeout_s=timeout_s)
    if crit.get("unavailable"):
        busy = crit.get("failure") == "circuit_open"
        verdict = GroundingVerdict(grounded=False, available=False, source="jev_s13",
                                   reason="JEV busy (circuit open)" if busy else "critic unavailable (fail-closed)")
        tr.step(label, "UNAVAILABLE", verdict.reason, (time.perf_counter() - t0) * 1000)
        return verdict
    verdict = GroundingVerdict(grounded=bool(crit.get("ok")), source="jev_s13",
                               reason=str(crit.get("concern") or "supported by passages"))
    tr.step(label, "GROUNDED" if verdict.grounded else "NOT GROUNDED", verdict.reason,
            (time.perf_counter() - t0) * 1000)
    return verdict


def passages_fallback(chunks: list[dict[str, Any]], *, max_passages: int = 3,
                      question: str = "") -> tuple[str, list[str]]:
    """Verbatim passages — grounded by definition — when no written answer could be verified.
    The passages that best match the question (and state its numbers) come first."""
    from agents.retriever import passage_relevance

    if question:
        order = sorted(range(len(chunks)), key=lambda i: (-passage_relevance(question, str(chunks[i].get("content") or "")), i))
        chunks = [chunks[i] for i in order]
    picked, seen = [], set()
    for c in chunks:
        text = " ".join(str(c.get("content") or "").split())
        src = str(c.get("source") or "document")
        if not text or (src, text[:80]) in seen:
            continue
        seen.add((src, text[:80]))
        cut = text[:600]
        if len(text) > 600:
            cut = re.sub(r"\s+\S*$", "", cut) + " …"
        picked.append((src, cut))
        if len(picked) >= max_passages:
            break
    if not picked:
        return "", []
    body = "\n\n".join(f"> {text}\n>\n> — *{src}*" for src, text in picked)
    intro = "I couldn't verify a written summary, so here are the most relevant passages from the documents:"
    return f"{intro}\n\n{body}", sorted({s for s, _ in picked})
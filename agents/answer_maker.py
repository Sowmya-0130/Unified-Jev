"""llm_answer_maker: streamed, well-structured answers written only from retrieved passages."""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any, AsyncIterator

from integrations.knowledge import strip_guess
from integrations.llm import astream_text, chat_json

NOT_FOUND = "NOT_FOUND"
# "SOURCES: a.pdf, b.pdf" on its own line or glued to the end of the last sentence.
_SOURCES_RE = re.compile(r"(?im)(?:^|\s)SOURCES?\s*:\s*([^\n]+?)\s*$")
# A sentence that only says the passages lack the answer is not an answer (it must not be shown as one).
_NON_ANSWER_RE = re.compile(
    r"(?i)^\W*(?:the\s+)?(?:[\w-]+\s+){0,3}(?:passages?|documents?|context|sources?|text|polic(?:y|ies))\s+"
    r"(?:do|does|did)\s*(?:not|n't)\s+(?:state|mention|specify|provide|contain|include|say|cover|give|list)"
    r"|^\W*(?:i\s+)?(?:could|can)\s*(?:not|n't)\s+find|^\W*no\s+(?:relevant\s+)?information"
    r"|^\W*(?:this|that|the)\s+(?:information|detail|number|value)\s+is\s+not\s+(?:provided|available|stated|mentioned)"
)

_RULES = (
    "Answer strictly from the passage matching the question's qualifiers (for example region, product, "
    "country or employee type) and cite only that document. Include every number and condition stated in it, "
    "copying numbers exactly as written (keep digits, e.g. 'twenty (20) days' -> keep '20'). "
    "Never invent policy facts, numbers or entities."
)
STREAM_SYSTEM = (
    "You are an enterprise assistant answering ONLY from the provided document passages. " + _RULES +
    " Format: start with a one-sentence direct answer, then short '-' bullet points (never numbered lists) for conditions or steps when "
    "useful (Markdown). Last line exactly: 'SOURCES: <file1>, <file2>' using the passages' source names. "
    f"If the passages do not answer the question, reply exactly {NOT_FOUND}."
)
JSON_SYSTEM = (
    "You answer ONLY from provided document chunks. " + _RULES +
    ' Return JSON {"answer":"...","sources":["file.pdf"]}. If insufficient, return an empty answer "". '
    "Cite real source values from the chunks."
)


def is_non_answer(text: str) -> bool:
    return bool(_NON_ANSWER_RE.search((text or "").strip()))


def payload(question: str, chunks: list[dict[str, Any]]) -> str:
    return json.dumps({"question": question, "passages": [
        {"source": c.get("source"), "content": c.get("content")} for c in chunks
    ]}, ensure_ascii=False)


def split_sources(text: str, chunks: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Separate the trailing SOURCES line; default to the passages' sources."""
    sources: list[str] = []
    m = None
    for m in _SOURCES_RE.finditer(text or ""):
        pass
    body = text or ""
    if m is not None:
        sources = [s.strip().strip("`*") for s in m.group(1).split(",") if s.strip()]
        body = (body[: m.start()] + body[m.end():]).strip()
    body = strip_guess(body.strip())
    if NOT_FOUND in body or body.lower().startswith("not found") or is_non_answer(body):
        return "", sources
    if body and not sources:
        sources = sorted({str(c.get("source")) for c in chunks if c.get("source")})[:5]
    return body, sources


async def stream_answer(question: str, chunks: list[dict[str, Any]], *, timeout_s: float) -> AsyncIterator[str]:
    async for delta in astream_text(STREAM_SYSTEM, payload(question, chunks), agent="llm_answer_maker",
                                    timeout_s=timeout_s, max_tokens=900):
        yield delta


LEGACY_JSON_SYSTEM = (
    "You answer ONLY from provided document chunks. "
    "Answer strictly from the document matching question qualifiers "
    "(for example location, product, country or employee type). Cite only that document "
    "and include every number and condition stated in it. JSON "
    '{"answer":"...","sources":["file.pdf"]}. If insufficient, return empty answer "". '
    "Cite real PDF_Name values from chunks as sources. Never invent policy facts. "
    "Copy every number exactly as written in the chunk, "
    "including digits (e.g. 'twenty (20) days' -> keep '20'). Include all conditions."
)


async def answer_json(question: str, chunks: list[dict[str, Any]], *, timeout_s: float) -> tuple[str, list[str]]:
    """Second opinion with the proven JSON prompt, used once when the streamed pass found no answer."""
    data = await asyncio.to_thread(
        chat_json, LEGACY_JSON_SYSTEM,
        json.dumps({"question": question, "chunks": [
            {"source": c.get("source"), "content": c.get("content")} for c in chunks
        ]}, ensure_ascii=False),
        agent="llm_answer_maker_json", timeout_s=timeout_s, reasoning_effort="minimal",
    )
    answer = strip_guess(str(data.get("answer") or "")).strip()
    if answer.lower().startswith("not found") or is_non_answer(answer):
        answer = ""
    sources = [str(s) for s in (data.get("sources") or [])]
    if answer and not sources:
        sources = sorted({str(c.get("source")) for c in chunks if c.get("source")})[:5]
    return answer, sources


async def regenerate(question: str, chunks: list[dict[str, Any]], concern: str, *, timeout_s: float) -> tuple[str, list[str]]:
    data = await asyncio.to_thread(
        chat_json,
        JSON_SYSTEM + f" A previous answer was rejected by the grounding check ({concern}); "
        "state only what the passages say.",
        payload(question, chunks), agent="llm_answer_maker_regen", timeout_s=timeout_s,
        reasoning_effort="minimal",
    )
    answer = strip_guess(str(data.get("answer") or "")).strip()
    if answer.lower().startswith("not found") or is_non_answer(answer):
        answer = ""
    sources = [str(s) for s in (data.get("sources") or [])]
    if answer and not sources:
        sources = sorted({str(c.get("source")) for c in chunks if c.get("source")})[:5]
    return answer, sources
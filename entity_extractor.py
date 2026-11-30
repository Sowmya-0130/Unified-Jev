"""Agent 1 — Product / entity extractor (LLM + regex fallback)."""
from __future__ import annotations

import json
import re
from typing import Any

_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_QUOTED_RE = re.compile(r"[\"']([^\"']{2,80})[\"']")
_FOR_OF_OPEN_RE = re.compile(
    r"\b(?:for|of|on)\s+([A-Za-z][A-Za-z0-9\s\-]{1,80}?)(?="
    r"\s+in\s+20\d{2}"
    r"|\s+in\s+the\s+last\b"
    r"|\s+orders?\b"
    r"|\s+from\b"
    r"|\s+with\b"
    r"|\s+across\b"
    r"|\s+using\b"
    r"|\s+in\s+[a-z_]+\s+[a-z_]*\s*data\b"
    r"|\s*\?"
    r"|$"
    r")",
    re.I,
)
_ENTITY_TRAILING_NOISE_RE = re.compile(
    r"\s+(?:orders?|in\s+the\s+last\b.*|in\s+20\d{2}\b.*|"
    r"from\b.*|with\b.*|across\b.*)$",
    re.I,
)
_PRODUCTISH_RE = re.compile(
    r"\b([A-Z][a-zA-Z0-9]+(?:\s+[A-Z][a-zA-Z0-9]+){1,4})\b"
)

EXTRACTOR_SYSTEM = (
    "You are an Entity Extractor for analytics questions. "
    "Extract concrete filter values from the user question: "
    "named products/people/orgs, places/regions/countries, "
    "categories, statuses, types, segments. "
    "Do NOT extract filler phrases (our clients, how many, in total, we have). "
    "Examples: "
    "'clients in Europe' -> [\"Europe\"]; "
    "'orders for Kevlar Gloves' -> [\"Kevlar Gloves\"]; "
    "'product categories' -> []. "
    "Preserve the user's spelling; downstream will match case-insensitively "
    "to catalog Samples. "
    "Output ONLY a JSON list of strings. If no specific entities exist, output []."
)


def _clean_entity_phrase(phrase: str) -> str:
    p = (phrase or "").strip(" ,.;:")
    p = _ENTITY_TRAILING_NOISE_RE.sub("", p).strip(" ,.;:")
    return p


def extract_entities_regex(question: str) -> list[str]:
    """Fast regex extraction (no DB, no LLM)."""
    q = question or ""
    found: list[str] = []
    for m in _QUOTED_RE.finditer(q):
        found.append(m.group(1).strip())
    for m in _FOR_OF_OPEN_RE.finditer(q):
        phrase = _clean_entity_phrase(m.group(1))
        if phrase and not re.search(r"\btop\s+\d+\b", phrase, re.I):
            parts = re.split(r"\s+and\s+", phrase, flags=re.I)
            if len(parts) > 1 and all(len(p.split()) >= 2 for p in parts if p.strip()):
                found.extend(_clean_entity_phrase(p) for p in parts if p.strip())
            else:
                found.append(phrase)
    for m in _PRODUCTISH_RE.finditer(q):
        phrase = _clean_entity_phrase(m.group(1))
        if len(phrase.split()) >= 2:
            found.append(phrase)
    for m in _YEAR_RE.finditer(q):
        found.append(m.group(1))

    out: list[str] = []
    seen: set[str] = set()
    for p in found:
        key = p.lower()
        if key in seen or len(p) < 2:
            continue
        seen.add(key)
        out.append(p)
    return out


# Back-compat alias used across the repo.
def extract_entities(question: str) -> list[str]:
    return extract_entities_regex(question)


def _parse_entity_list(raw: str) -> list[str] | None:
    text = (raw or "").strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.I)
    text = re.sub(r"```\s*$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\[[^\]]*\]", text, flags=re.DOTALL)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    if not isinstance(data, list):
        return None
    out: list[str] = []
    seen: set[str] = set()
    for item in data:
        s = str(item or "").strip()
        key = s.lower()
        if not s or key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def extract_entities_llm(question: str) -> list[str] | None:
    """LLM product extractor; returns None on failure (caller falls back)."""
    try:
        from API_unified import ENTITY_EXTRACTOR_LLM_TIMEOUT_S, ENTITY_EXTRACTOR_USE_LLM

        if not ENTITY_EXTRACTOR_USE_LLM:
            return None
        from fast_llm import chat_json_or_text

        raw = chat_json_or_text(
            system=EXTRACTOR_SYSTEM,
            user=f"Question: {question}",
            timeout_s=float(ENTITY_EXTRACTOR_LLM_TIMEOUT_S),
            max_tokens=128,
        )
        return _parse_entity_list(raw)
    except Exception:  # noqa: BLE001
        return None


def run_entity_extractor(ctx: Any, *, use_llm: bool | None = None) -> list[str]:
    """
    Agent 1 entry: fill ContextManager.extracted_entities.
    Prefer fast LLM when enabled; always fall back to regex.
    """
    q = str(getattr(ctx, "user_question", "") or "")
    ents: list[str] | None = None
    if use_llm is not False:
        ents = extract_entities_llm(q)
    if ents is None:
        ents = extract_entities_regex(q)
    ctx.extracted_entities = list(ents or [])
    try:
        from jev_trace import trace_stdout

        trace_stdout(f"Extracted Entities: {ctx.extracted_entities!r}")
    except Exception:  # noqa: BLE001
        pass
    return list(ctx.extracted_entities)

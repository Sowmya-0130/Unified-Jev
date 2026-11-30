"""Question result-shape detection (catalog-agnostic; no entity/table names)."""
from __future__ import annotations

import re

_TOP_N_RE = re.compile(r"\btop\s+\d+\b", re.I)
_LIST_RE = re.compile(
    r"\b(list|which|what are|show(?:\s+me)?|name the|rank(?:ed|ing)?)\b",
    re.I,
)
_SCALAR_RE = re.compile(
    r"\b(how many|number of|count of|total(?:\s+of)?|sum of|combined|"
    r"what is the (?:total|sum|count|average|avg)|average|avg)\b",
    re.I,
)
_SCALAR_PROSE_RE = re.compile(
    r"\b(?:based on the database,\s*)?(?:the result is|that comes to|"
    r"here'?s what i found|there are)\b",
    re.I,
)


def detect_question_shape(question: str) -> str:
    """
    Return one of: top_n | list | breakdown | scalar | other.
    Generic linguistic cues only — never product/table names.
    """
    q = (question or "").strip()
    if not q:
        return "other"
    if _TOP_N_RE.search(q):
        return "top_n"
    # Cycle 77: generic "by <dim>" wins over average/scalar (e.g. by gender).
    if re.search(
        r"\b(breakdown|per\s+\w+|each\s+\w+|for\s+each\s+\w+)\b|"
        r"\bby\s+[A-Za-z][\w\-]*\b",
        q,
        re.I,
    ):
        return "breakdown"
    if _LIST_RE.search(q) and not _SCALAR_RE.search(q):
        return "list"
    if _SCALAR_RE.search(q):
        return "scalar"
    if _LIST_RE.search(q):
        return "list"
    return "other"


def shape_wants_multi_row(shape: str) -> bool:
    return (shape or "") in ("top_n", "list", "breakdown")


_ACROSS_ALL_RE = re.compile(
    r"\b(across\s+all|every\s+system|all\s+systems|all\s+schemas|"
    r"all\s+databases|combined\s+across)\b",
    re.I,
)


def question_wants_global_aggregate(question: str) -> bool:
    """
    Cycle 91: single global COUNT/SUM/AVG with no product/fine entity filter.
    Excludes top-N/list/breakdown and explicit across-all / multi-item combined.
    """
    q = (question or "").strip()
    if not q:
        return False
    if _ACROSS_ALL_RE.search(q):
        return False
    if shape_wants_multi_row(detect_question_shape(q)):
        return False
    ql = q.lower()
    if not re.search(
        r"\b(how\s+many|number\s+of|count|total|sum|average|avg|mean)\b",
        ql,
    ):
        return False
    # Multi-item combined spend ("Boots and Gloves") is not a global single-table total.
    if re.search(r"\bcombined\b", ql) and re.search(r"\band\b", ql):
        return False
    try:
        from schema_linker import (
            question_wants_document_fine,
            question_wants_product_amount,
        )

        if question_wants_product_amount(q) or question_wants_document_fine(q):
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


def answer_looks_like_scalar_prose(answer: str) -> bool:
    text = (answer or "").strip()
    if not text:
        return False
    if _SCALAR_PROSE_RE.search(text):
        return True
    # Single bold/plain number with almost no list structure.
    if re.fullmatch(
        r"(?i)(?:based on the database,\s*)?(?:the result is|that comes to)\s*"
        r"\*?\*?[\d,.]+\*?\*?\.?",
        text.strip(),
    ):
        return True
    return False

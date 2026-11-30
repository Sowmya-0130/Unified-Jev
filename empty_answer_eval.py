"""Acceptance helpers for expect_empty answers (marker + numeric guard)."""
from __future__ import annotations

import re

from question_time import parse_time_window

_EMPTY_MARKERS = (
    "no matching",
    "no data",
    "none",
    "not found",
    "no orders",
    "no records",
    "empty",
    "couldn't find",
    "could not find",
    "couldn't pin",
    "could not pin",
    "nothing matched",
    "no match",
    "happy to dig",
    "looked that up",
    "matching rows",
    "rephrase",
)

_NUM_RE = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?")


def _nums(text: str) -> set[float]:
    out: set[float] = set()
    for m in _NUM_RE.finditer(text or ""):
        raw = m.group(0).replace(",", "")
        try:
            out.add(float(raw))
        except ValueError:
            pass
    return out


def allowed_numbers_for_question(question: str) -> set[float]:
    """Numbers echoed from the question text or parsed time-window filters."""
    allowed = _nums(question or "")
    tw = parse_time_window(question or "")
    if tw and tw.months is not None:
        allowed.add(float(tw.months))
    return allowed


def empty_answer_acceptable(answer: str, question: str) -> bool:
    """
    PASS when every numeric literal is allowed (question/time) or zero, AND
    either empty phrasing is present or a zero total is stated.
    """
    al = (answer or "").lower()
    allowed = allowed_numbers_for_question(question)
    nums = _nums(answer)
    for n in nums:
        if n == 0.0 or n in allowed:
            continue
        return False
    if any(m in al for m in _EMPTY_MARKERS):
        return True
    # ChatGPT-style zero aggregate: "... is **0.0**" (plus maybe "2 months").
    if any(n == 0.0 for n in nums):
        return True
    return False

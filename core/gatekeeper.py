"""Gatekeeper (code only): reads the parallel checks and decides what happens next.

Phase 1 (pre-flight): Blocked -> stop · Cached -> answer now · named out-of-scope table -> stop.
Phase 2 (dispatch, after retrieval scored the documents): Unclear -> ask the user ·
documents / database / both -> go.
"""
from __future__ import annotations

from core.models import CacheResult, GateAction, GateDecision, LinkResult, RouteResult, SafetyResult


def preflight(safety: SafetyResult, cache: CacheResult | None, link: LinkResult | None) -> GateDecision | None:
    """Return a terminal decision, or None to continue."""
    if not safety.allowed:
        message = (
            "The safety service is busy. Please try again in a minute."
            if safety.busy else "I could not safely answer that question."
        )
        return GateDecision(action=GateAction.BLOCKED, message=message, note=safety.reason)
    if cache is not None and cache.hit:
        return GateDecision(action=GateAction.CACHED, note=cache.note)
    if link is not None and link.kind == "OUT_OF_SCOPE":
        return GateDecision(action=GateAction.OUT_OF_SCOPE, note="question names an internal/excluded table")
    return None


def dispatch(route: RouteResult, link: LinkResult, *, docs_score: float, docs_threshold: float,
             is_internal) -> GateDecision:
    """Combine S4's route with the final schema link. `is_internal(dataset) -> bool`."""
    r = route.route
    note = ""
    if r == "DOCS" and link.named_dataset and not is_internal(link.named_dataset):
        r, note = "BOTH", f"question names dataset {link.named_dataset}"
    if r == "DOCS":
        return GateDecision(action=GateAction.GO, route="DOCS", note=note or "S4 documents")
    kind = link.kind
    if kind == "OUT_OF_SCOPE":
        return GateDecision(action=GateAction.OUT_OF_SCOPE, note="dataset out of scope")
    if kind == "CLARIFY":
        if not link.options:
            return GateDecision(action=GateAction.CLARIFY, clarify_question="Which dataset should I use?")
        return GateDecision(action=GateAction.CLARIFY, options=link.options,
                            clarify_question=f"Which {link.term or 'dataset'} did you mean?",
                            note=f"term '{link.term}' in {len(link.options)} datasets")
    if kind == "DOCS":
        return GateDecision(action=GateAction.GO, route="DOCS", note="no dataset matches; documents")
    if kind == "DOCS_OR_OOS":
        return GateDecision(action=GateAction.GO, route="DOCS", docs_min_score=docs_threshold,
                            note=f"documents only if score >= {docs_threshold:.2f} (score {docs_score:.2f})")
    dataset = link.dataset
    if not dataset or is_internal(dataset):
        return GateDecision(action=GateAction.OUT_OF_SCOPE, note="no usable dataset")
    return GateDecision(action=GateAction.GO, route="BOTH" if r == "BOTH" else "SQL", dataset=dataset,
                        stripped_question=link.stripped_question, note=note)

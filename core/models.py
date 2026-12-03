"""Typed, validated contracts between the pre-flight checks, the gatekeeper, the agents and the UI."""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from core.status import Status

Route = Literal["SQL", "DOCS", "BOTH"]
RetrievalMode = Literal["vector", "hybrid", "keyword", "graph"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SafetyResult(_Model):
    allowed: bool
    reason: str = "ok"
    source: Literal["rules", "jev", "fail_closed"] = "jev"
    busy: bool = False


class RouteResult(_Model):
    route: Route
    confidence: float = 0.0
    source: Literal["jev", "fallback", "user_pick"] = "jev"
    note: str = ""


class CacheResult(_Model):
    hit: bool = False
    kind: Literal["none", "exact", "semantic"] = "none"
    similarity: float = 0.0
    response: dict[str, Any] | None = None
    note: str = ""


class LinkResult(_Model):
    """Code-only schema linking against the live catalog (no LLM call)."""

    kind: str  # USE | CLARIFY | DOCS | DOCS_OR_OOS | OUT_OF_SCOPE
    dataset: str | None = None
    term: str | None = None
    options: list[dict[str, Any]] = Field(default_factory=list)
    stripped_question: str | None = None
    named_dataset: str | None = None


class GateAction(str, Enum):
    BLOCKED = "BLOCKED"
    CACHED = "CACHED"
    CLARIFY = "CLARIFY"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    GO = "GO"


class GateDecision(_Model):
    action: GateAction
    route: Route | None = None
    dataset: str | None = None
    message: str = ""
    options: list[dict[str, Any]] = Field(default_factory=list)
    clarify_question: str | None = None
    docs_min_score: float | None = None  # documents answer only when retrieval is at least this good
    stripped_question: str | None = None
    note: str = ""


class RetrievedChunk(_Model):
    source: str
    content: str
    score: float = 0.0


class GroundingVerdict(_Model):
    grounded: bool
    available: bool = True
    reason: str = ""
    source: Literal["jev_s13", "code", "fallback"] = "code"


EventType = Literal[
    "step",       # one timeline line (agent, decision, detail, ms)
    "status",     # short progress label for the UI spinner
    "token",      # streamed text delta for a section
    "replace",    # replace a section's draft text (after a failed grounding check)
    "table",      # deterministic markdown answer for the database section
    "sql",        # executed SQL
    "sources",    # document sources
    "clarify",    # clickable options
    "final",      # final response dict (same shape as run_pipeline output)
]
Section = Literal["database", "documents", "insight", "message"]


class Event(_Model):
    type: EventType
    section: Section | None = None
    text: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


def final_event(response: dict[str, Any]) -> Event:
    return Event(type="final", data={"response": response})


def is_ok(response: dict[str, Any]) -> bool:
    return str(response.get("status")) == Status.OK.value

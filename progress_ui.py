"""User-facing progress labels for Streamlit (no backend jargon)."""
from __future__ import annotations

from typing import Callable

STAGE_UNDERSTANDING = "understanding"
STAGE_CONNECTING = "connecting"
STAGE_DATABASE = "database"
STAGE_CHECKING = "checking"
STAGE_DOCUMENTS = "documents"
STAGE_SYNTHESIS = "synthesis"

USER_PROGRESS_LABELS: dict[str, str] = {
    STAGE_UNDERSTANDING: "Thinking…",
    STAGE_CONNECTING: "Connecting to your data…",
    STAGE_DATABASE: "📊 Fetching data from database...",
    STAGE_CHECKING: "Checking results…",
    STAGE_DOCUMENTS: "📄 Analyzing relevant documents...",
    STAGE_SYNTHESIS: "✨ Writing your answer…",
}

ORDERED_STAGES: tuple[str, ...] = (
    STAGE_UNDERSTANDING,
    STAGE_CONNECTING,
    STAGE_DATABASE,
    STAGE_CHECKING,
    STAGE_DOCUMENTS,
    STAGE_SYNTHESIS,
)


def label_for_stage(stage: str) -> str:
    return USER_PROGRESS_LABELS.get(stage, USER_PROGRESS_LABELS[STAGE_UNDERSTANDING])


PartialPayload = dict[str, object]

ProgressCallback = Callable[[str, PartialPayload | None], None]
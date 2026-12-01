"""Format recent user/assistant turns for LLM prompts."""
from __future__ import annotations

from typing import Any


def trim_chat_history(
    history: list[dict[str, Any]] | None,
    *,
    max_pairs: int = 3,
) -> list[dict[str, str]]:
    if not history:
        return []
    out: list[dict[str, str]] = []
    for row in history:
        if not isinstance(row, dict):
            continue
        user = str(row.get("user") or row.get("question") or "").strip()
        assistant = str(row.get("assistant") or row.get("answer") or "").strip()
        if user or assistant:
            out.append({"user": user, "assistant": assistant})
    return out[-max_pairs:]


def format_chat_history_block(history: list[dict[str, Any]] | None) -> str:
    pairs = trim_chat_history(history)
    if not pairs:
        return ""
    lines: list[str] = []
    for row in pairs:
        if row.get("user"):
            lines.append(f"User: {row['user']}")
        if row.get("assistant"):
            lines.append(f"Assistant: {row['assistant']}")
    body = "\n".join(lines)
    return (
        f"\nHere is the recent conversation context:\n{body}\n"
        "If the user uses pronouns (it, those, their), resolve them using this context "
        "before generating SQL.\n"
    )
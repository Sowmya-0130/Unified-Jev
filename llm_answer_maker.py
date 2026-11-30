"""Agent 4 — Policy / Docs Synthesizer (grounded answers from passages)."""
from __future__ import annotations

from typing import Any


POLICY_SYNTHESIZER_SYSTEM = (
    "You are a Policy Synthesizer. Answer the user's question using ONLY the "
    "provided passages. Do not hallucinate. If the answer is not in the passages, "
    "say 'Not found in documents'. "
    "Answer strictly from the document matching the question qualifiers "
    "(for example offshore vs onsite, product or country). Cite only that document "
    "and include every number and condition stated in it."
)


def build_docs_synthesizer_prompt(
    *,
    user_question: str,
    passages: Any,
    chat_history: list | None = None,
) -> str:
    """Prompt for llm_answer_maker — grounded document answer only."""
    hist = ""
    if chat_history:
        try:
            from chat_memory import trim_chat_history

            hist = f"\nPrior chat (optional context):\n{trim_chat_history(chat_history)}\n"
        except Exception:  # noqa: BLE001
            hist = ""
    return (
        f"{POLICY_SYNTHESIZER_SYSTEM}\n\n"
        f"User question: {user_question}\n"
        f"{hist}"
        f"Passages:\n{passages}\n\n"
        "Answer using ONLY the passages above."
    )

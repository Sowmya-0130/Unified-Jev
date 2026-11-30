"""Short Azure chat completions for specialist agents (extractor / auditor)."""
from __future__ import annotations

from typing import Any


def chat_json_or_text(
    *,
    system: str,
    user: str,
    deployment: str | None = None,
    timeout_s: float = 2.5,
    max_tokens: int = 256,
    temperature: float | None = None,
) -> str:
    """
    One-shot Azure chat completion. Returns raw content string (may be JSON).
    Raises on hard failure; callers should fall back.
    """
    from API_unified import (
        AZURE_LLM_TEMPERATURE,
        AZURE_OPENAI_API_BASE,
        AZURE_OPENAI_API_KEY,
        AZURE_OPENAI_API_VERSION,
        FAST_LLM_DEPLOYMENT_NAME,
        GPT4_LLM_MODEL_DEPLOYMENT_NAME,
    )
    from openai import AzureOpenAI

    dep = (deployment or FAST_LLM_DEPLOYMENT_NAME or GPT4_LLM_MODEL_DEPLOYMENT_NAME or "").strip()
    if not dep or not AZURE_OPENAI_API_KEY or not AZURE_OPENAI_API_BASE:
        raise RuntimeError("fast_llm: Azure chat not configured")

    temp = AZURE_LLM_TEMPERATURE if temperature is None else float(temperature)
    client = AzureOpenAI(
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
        azure_endpoint=AZURE_OPENAI_API_BASE.rstrip("/"),
        timeout=max(0.5, float(timeout_s)),
    )
    kwargs: dict[str, Any] = {
        "model": dep,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temp,
    }
    # Prefer max_completion_tokens for newer deployments; fall back to max_tokens.
    try:
        resp = client.chat.completions.create(**kwargs, max_completion_tokens=int(max_tokens))
    except Exception:
        resp = client.chat.completions.create(**kwargs, max_tokens=int(max_tokens))
    choice = (resp.choices or [None])[0]
    if choice is None or choice.message is None:
        return ""
    return str(choice.message.content or "").strip()

"""One Azure OpenAI client; every request increments the trace LLM counter."""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from aurix.trace import get_trace

_ChatFn = Callable[..., dict[str, Any]]
_override: _ChatFn | None = None
_CLIENT = None


def set_chat_override(fn: _ChatFn | None) -> None:
    """Tests inject a mock; production leaves None."""
    global _override
    _override = fn


def warm_llm_client() -> None:
    """Create the shared Azure client once at process start."""
    _client()


def _client():
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    from openai import AzureOpenAI
    from API_unified import (
        AZURE_OPENAI_API_BASE,
        AZURE_OPENAI_API_KEY,
        AZURE_OPENAI_API_VERSION,
    )

    _CLIENT = AzureOpenAI(
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
        azure_endpoint=(AZURE_OPENAI_API_BASE or "").rstrip("/"),
    )
    return _CLIENT


def _deployment() -> str:
    from API_unified import GPT4_LLM_MODEL_DEPLOYMENT_NAME, FAST_LLM_DEPLOYMENT_NAME

    return (GPT4_LLM_MODEL_DEPLOYMENT_NAME or FAST_LLM_DEPLOYMENT_NAME or "").strip()


def _strip_fence(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


def chat_json(
    system: str,
    user: str,
    *,
    agent: str = "llm",
    timeout_s: float = 45.0,
    max_tokens: int = 2000,
    reasoning_effort: str | None = "low",
) -> dict[str, Any]:
    """Structured JSON chat. Counts every Azure request on the active Trace."""
    tr = get_trace()
    if _override is not None:
        tr.record_llm(agent, mock=True)
        out = _override(system=system, user=user, agent=agent)
        return out if isinstance(out, dict) else {}

    from API_unified import AZURE_LLM_TEMPERATURE

    client = _client()
    dep = _deployment()
    kwargs: dict[str, Any] = {
        "model": dep,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": float(AZURE_LLM_TEMPERATURE)
        if AZURE_LLM_TEMPERATURE is not None
        else 1,
        "timeout": max(1.0, float(timeout_s)),
        "response_format": {"type": "json_object"},
    }
    resp = None
    efforts = []
    if reasoning_effort:
        efforts.append(reasoning_effort)
        if reasoning_effort != "low":
            efforts.append("low")
    for effort in efforts or [None]:
        try:
            if effort:
                resp = client.chat.completions.create(
                    **kwargs,
                    max_completion_tokens=int(max_tokens),
                    reasoning_effort=effort,
                )
            else:
                resp = client.chat.completions.create(
                    **kwargs, max_completion_tokens=int(max_tokens)
                )
            break
        except TypeError:
            continue
        except Exception:
            continue
    if resp is None:
        try:
            resp = client.chat.completions.create(**kwargs, max_tokens=int(max_tokens))
        except Exception:
            resp = client.chat.completions.create(**kwargs)

    usage = getattr(resp, "usage", None)
    tr.record_llm(
        agent,
        response_id=getattr(resp, "id", None),
        prompt_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
        completion_tokens=getattr(usage, "completion_tokens", None) if usage else None,
    )
    content = ""
    if resp.choices:
        content = str(resp.choices[0].message.content or "")
    try:
        data = json.loads(_strip_fence(content))
        return data if isinstance(data, dict) else {"value": data}
    except json.JSONDecodeError:
        return {"raw": content}


def chat_text(
    system: str,
    user: str,
    *,
    agent: str = "llm",
    timeout_s: float = 45.0,
    max_tokens: int = 1200,
) -> str:
    data = chat_json(system, user, agent=agent, timeout_s=timeout_s, max_tokens=max_tokens)
    if "raw" in data and len(data) == 1:
        return str(data["raw"])
    if "answer" in data:
        return str(data["answer"])
    return json.dumps(data, ensure_ascii=False)

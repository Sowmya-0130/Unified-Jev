"""Azure OpenAI: sync JSON calls (thread-safe, deadline-bounded) and async token streaming.

Every request increments the trace LLM counter."""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Callable

import httpx

from core.executor import run_with_timeout
from core.trace import (
    RequestDeadlineExceeded,
    get_trace,
    record_deadline_hit,
    remaining_request_s,
    require_request_time,
)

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
    from core.config import (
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
    from core.config import GPT4_LLM_MODEL_DEPLOYMENT_NAME, FAST_LLM_DEPLOYMENT_NAME

    return (GPT4_LLM_MODEL_DEPLOYMENT_NAME or FAST_LLM_DEPLOYMENT_NAME or "").strip()


def _http_status(value: Any) -> int | None:
    response = getattr(value, "response", None) or getattr(value, "_response", None)
    status = getattr(response, "status_code", None) or getattr(value, "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _retry_after(value: Any) -> str | None:
    response = getattr(value, "response", None) or getattr(value, "_response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    return headers.get("Retry-After") or headers.get("retry-after")


def llm_timeline_detail(agent: str) -> str:
    calls = get_trace().llm_log
    call = next((row for row in reversed(calls) if row.get("agent") == agent), None)
    if not call:
        return ""
    prompt = call.get("prompt_tokens")
    completion = call.get("completion_tokens")
    tokens = (
        f"tokens {prompt}+{completion}"
        if prompt is not None or completion is not None
        else "tokens unavailable"
    )
    detail = [tokens, f"retries {int(call.get('retries') or 0)}"]
    status = call.get("last_http_status")
    if status is not None:
        detail[-1] += f" ({status})"
    deployment = str(call.get("model_deployment") or "").strip()
    if deployment:
        detail.append(f"model {deployment}")
    return " ".join(detail)


def estimate_cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    from core.config import AZURE_LLM_PRICE_PER_1K

    prices = list(AZURE_LLM_PRICE_PER_1K or [0.0, 0.0])
    pin = float(prices[0]) if prices else 0.0
    pout = float(prices[1]) if len(prices) > 1 else 0.0
    return (max(0, int(prompt_tokens)) / 1000.0) * pin + (
        max(0, int(completion_tokens)) / 1000.0
    ) * pout


def usage_summary_from_latency(latency: dict[str, Any] | None) -> dict[str, Any]:
    tokens = (latency or {}).get("llm_tokens") or {}
    prompt = int(tokens.get("prompt_tokens") or 0)
    completion = int(tokens.get("completion_tokens") or 0)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "reasoning_tokens": int(tokens.get("reasoning_tokens") or 0),
        "llm_api_calls": int(tokens.get("llm_api_calls") or 0),
        "est_cost_usd": round(estimate_cost_usd(prompt, completion), 6),
    }


def attach_usage_to_response(
    response: dict[str, Any], trace: dict[str, Any] | None
) -> dict[str, Any]:
    latency = (trace or {}).get("latency") if isinstance(trace, dict) else None
    summary = usage_summary_from_latency(latency if isinstance(latency, dict) else None)
    response["llm_usage"] = summary
    if isinstance(latency, dict):
        latency["est_cost_usd"] = summary["est_cost_usd"]
    return response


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
    request_remaining = require_request_time(f"{agent} (LLM)")
    call_deadline = time.monotonic() + max(
        0.001,
        min(
            float(timeout_s),
            request_remaining if request_remaining is not None else float(timeout_s),
        ),
    )

    def _bounded_call(call: Callable[[], Any]) -> Any:
        remaining = call_deadline - time.monotonic()
        request_left = remaining_request_s()
        if request_left is not None:
            if request_left <= 0:
                record_deadline_hit(f"{agent} (LLM)")
                raise RequestDeadlineExceeded(
                    f"request deadline exceeded before {agent} (LLM)"
                )
            remaining = min(remaining, request_left)
        if remaining <= 0:
            raise TimeoutError(f"{agent} LLM call deadline exceeded")
        def _invoke() -> Any:
            actual_remaining = call_deadline - time.monotonic()
            request_left = remaining_request_s()
            if request_left is not None:
                if request_left <= 0:
                    record_deadline_hit(f"{agent} (LLM)")
                    raise RequestDeadlineExceeded(
                        f"request deadline exceeded before {agent} (LLM)"
                    )
                actual_remaining = min(actual_remaining, request_left)
            if actual_remaining <= 0:
                raise TimeoutError(f"{agent} LLM call deadline exceeded")
            return call(
                httpx.Timeout(
                    connect=actual_remaining,
                    read=actual_remaining,
                    write=actual_remaining,
                    pool=actual_remaining,
                )
            )

        return run_with_timeout(_invoke, remaining)

    if _override is not None:
        tr.record_llm(
            agent,
            mock=True,
            prompt_tokens=0,
            completion_tokens=0,
            retries=0,
            last_http_status=None,
            model_deployment="mock",
        )
        out = _bounded_call(
            lambda _timeout: _override(system=system, user=user, agent=agent)
        )
        return out if isinstance(out, dict) else {}

    from core.config import AZURE_LLM_TEMPERATURE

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
        "response_format": {"type": "json_object"},
    }

    def _create(**call_kwargs: Any) -> Any:
        return _bounded_call(
            lambda timeout: client.chat.completions.create(
                **call_kwargs, timeout=timeout
            )
        )

    resp = None
    retries = 0
    last_http_status = None
    efforts = []
    if reasoning_effort:
        efforts.append(reasoning_effort)
        if reasoning_effort != "low":
            efforts.append("low")
    for effort in efforts or [None]:
        try:
            if effort:
                resp = _create(
                    **kwargs,
                    max_completion_tokens=int(max_tokens),
                    reasoning_effort=effort,
                )
            else:
                resp = _create(
                    **kwargs, max_completion_tokens=int(max_tokens)
                )
            break
        except RequestDeadlineExceeded:
            raise
        except TypeError:
            retries += 1
            logging.getLogger("integrations.llm").warning(
                "%s retry %s Retry-After=%s",
                agent,
                retries,
                "unavailable",
            )
            continue
        except Exception as exc:
            retries += 1
            last_http_status = _http_status(exc)
            logging.getLogger("integrations.llm").warning(
                "%s retry %s Retry-After=%s",
                agent,
                retries,
                _retry_after(exc) or "unavailable",
            )
            continue
    if resp is None:
        try:
            resp = _create(**kwargs, max_tokens=int(max_tokens))
        except RequestDeadlineExceeded:
            raise
        except Exception as exc:
            retries += 1
            last_http_status = _http_status(exc)
            logging.getLogger("integrations.llm").warning(
                "%s retry %s Retry-After=%s",
                agent,
                retries,
                _retry_after(exc) or "unavailable",
            )
            try:
                resp = _create(**kwargs)
            except RequestDeadlineExceeded:
                raise
            except Exception as final_exc:
                last_http_status = _http_status(final_exc) or last_http_status
                tr.record_llm(
                    agent,
                    prompt_tokens=None,
                    completion_tokens=None,
                    retries=retries,
                    last_http_status=last_http_status,
                    model_deployment=dep,
                )
                raise

    usage = getattr(resp, "usage", None)
    response_status = _http_status(resp)
    tr.record_llm(
        agent,
        response_id=getattr(resp, "id", None),
        prompt_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
        completion_tokens=getattr(usage, "completion_tokens", None) if usage else None,
        retries=retries,
        last_http_status=response_status if response_status is not None else 200,
        model_deployment=dep,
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


# ---------------------------------------------------------------------------- async streaming
_StreamFn = Callable[..., Any]
_stream_override: _StreamFn | None = None
_ASYNC_CLIENTS: dict[int, Any] = {}


def set_stream_override(fn: _StreamFn | None) -> None:
    """Tests inject fn(system=, user=, agent=) -> list[str] of text deltas."""
    global _stream_override
    _stream_override = fn


def _async_client():
    import asyncio

    from openai import AsyncAzureOpenAI

    from core.config import AZURE_OPENAI_API_BASE, AZURE_OPENAI_API_KEY, AZURE_OPENAI_API_VERSION

    loop_id = id(asyncio.get_running_loop())
    client = _ASYNC_CLIENTS.get(loop_id)
    if client is None:
        client = _ASYNC_CLIENTS[loop_id] = AsyncAzureOpenAI(
            api_key=AZURE_OPENAI_API_KEY,
            api_version=AZURE_OPENAI_API_VERSION,
            azure_endpoint=(AZURE_OPENAI_API_BASE or "").rstrip("/"),
        )
    return client


async def astream_text(
    system: str,
    user: str,
    *,
    agent: str,
    timeout_s: float = 30.0,
    max_tokens: int = 900,
    reasoning_effort: str | None = "minimal",
):
    """Yield text deltas as they arrive. Bounded by timeout_s and the request deadline."""
    import asyncio

    tr = get_trace()
    left = require_request_time(f"{agent} (LLM stream)")
    budget = max(0.001, min(float(timeout_s), left if left is not None else float(timeout_s)))
    if _stream_override is not None:
        tr.record_llm(agent, mock=True, prompt_tokens=0, completion_tokens=0, retries=0,
                      last_http_status=None, model_deployment="mock")
        for piece in _stream_override(system=system, user=user, agent=agent) or []:
            yield str(piece)
        return
    from core.config import AZURE_LLM_TEMPERATURE

    dep = _deployment()
    kwargs: dict[str, Any] = {
        "model": dep,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": float(AZURE_LLM_TEMPERATURE) if AZURE_LLM_TEMPERATURE is not None else 1,
        "max_completion_tokens": int(max_tokens),
        "stream": True,
    }
    if reasoning_effort:
        kwargs["reasoning_effort"] = reasoning_effort
    completion_tokens = 0
    try:
        async with asyncio.timeout(budget):
            try:
                stream = await _async_client().chat.completions.create(**kwargs, timeout=budget)
            except Exception as exc:  # noqa: BLE001 - some deployments reject reasoning_effort
                if "reasoning" not in str(exc).lower() and not isinstance(exc, TypeError):
                    raise
                kwargs.pop("reasoning_effort", None)
                stream = await _async_client().chat.completions.create(**kwargs, timeout=budget)
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content or ""
                if delta:
                    completion_tokens += 1
                    yield delta
    finally:
        tr.record_llm(agent, prompt_tokens=None, completion_tokens=completion_tokens, retries=0,
                      last_http_status=200, model_deployment=dep, streamed=True)

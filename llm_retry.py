"""Exponential backoff for Azure OpenAI rate limits (429) on orchestrator LLM turns."""
from __future__ import annotations

import random
import re
import time
from typing import Any, Callable


def is_rate_limit_error(exc: BaseException) -> bool:
    if exc is None:
        return False
    name = type(exc).__name__.lower()
    if "ratelimit" in name or "rate_limit" in name:
        return True
    msg = str(exc).lower()
    return (
        "429" in msg
        or "too many requests" in msg
        or "rate limit" in msg
        or "exceeded" in msg and "token" in msg
    )


def _extract_retry_after_s(exc: BaseException) -> float | None:
    msg = str(exc)
    m = re.search(r"retry after[:\s]+(\d+(?:\.\d+)?)", msg, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*s(?:ec)?\b", msg, re.I)
    if m and "429" in msg:
        return float(m.group(1))
    return None


def backoff_sleep_s(attempt: int, *, exc: BaseException | None = None) -> float:
    from API_unified import AZURE_LLM_RETRY_BASE_MS

    base = max(0.25, float(AZURE_LLM_RETRY_BASE_MS) / 1000.0)
    wait = base * (2**attempt)
    if exc is not None:
        retry_after = _extract_retry_after_s(exc)
        if retry_after is not None:
            wait = max(wait, retry_after)
    jitter = random.uniform(0.0, min(0.5, wait * 0.25))
    return wait + jitter


def call_with_rate_limit_retry(fn: Callable[[], Any], *, agent_name: str = "LLM") -> Any:
    from API_unified import AZURE_LLM_MAX_RETRIES

    max_attempts = max(1, int(AZURE_LLM_MAX_RETRIES) + 1)
    last_exc: BaseException | None = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if not is_rate_limit_error(exc) or attempt + 1 >= max_attempts:
                raise
            wait_s = backoff_sleep_s(attempt, exc=exc)
            try:
                from jev_trace import trace_stdout

                trace_stdout(
                    f"{agent_name} rate limited — retry in {wait_s:.1f}s "
                    f"(attempt {attempt + 1}/{max_attempts})"
                )
            except Exception:  # noqa: BLE001
                pass
            time.sleep(wait_s)
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("LLM retry exhausted")
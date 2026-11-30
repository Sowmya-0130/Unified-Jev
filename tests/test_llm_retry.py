"""LLM 429 backoff for agent_runner."""
from __future__ import annotations

import pytest

from llm_retry import backoff_sleep_s, call_with_rate_limit_retry, is_rate_limit_error


class RateLimitError(Exception):
    pass


def test_is_rate_limit_error_variants():
    assert is_rate_limit_error(RateLimitError("429 Too Many Requests"))
    assert is_rate_limit_error(RuntimeError("HTTP 429 from Azure"))
    assert not is_rate_limit_error(ValueError("bad json"))


def test_backoff_increases_with_attempt(monkeypatch):
    monkeypatch.setattr("API_unified.AZURE_LLM_RETRY_BASE_MS", 1000, raising=False)
    a0 = backoff_sleep_s(0)
    a1 = backoff_sleep_s(1)
    assert 0.25 <= a0 <= 2.0
    assert a1 >= a0


def test_call_with_rate_limit_retry_succeeds_after_429(monkeypatch):
    monkeypatch.setattr("API_unified.AZURE_LLM_MAX_RETRIES", 3, raising=False)
    sleeps: list[float] = []

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)

    monkeypatch.setattr("llm_retry.time.sleep", fake_sleep)
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RateLimitError("429 Too Many Requests")
        return "ok"

    assert call_with_rate_limit_retry(fn, agent_name="TestAgent") == "ok"
    assert calls["n"] == 3
    assert len(sleeps) == 2


def test_call_with_rate_limit_retry_non_429_raises(monkeypatch):
    monkeypatch.setattr("API_unified.AZURE_LLM_MAX_RETRIES", 3, raising=False)

    def fn():
        raise ValueError("nope")

    with pytest.raises(ValueError, match="nope"):
        call_with_rate_limit_retry(fn)
from __future__ import annotations

import time
from types import SimpleNamespace

import httpx

import aurix.docs_agent as docs_agent
import aurix.jev as jev
from aurix.safety import check_safety
from aurix.status import Status


class _BusyJev:
    def __init__(self) -> None:
        self.calls = 0

    def post(self, url, **kwargs):
        self.calls += 1
        request = httpx.Request("POST", url)
        return httpx.Response(
            529,
            headers={"Retry-After": "2"},
            request=request,
        )


def _reset_breaker(monkeypatch, clock):
    monkeypatch.setattr(jev, "JEV_API_KEY", "offline-test-key")
    monkeypatch.setattr(jev, "_BREAKER_FAILURES", 0)
    monkeypatch.setattr(jev, "_BREAKER_OPEN_UNTIL", 0.0)
    monkeypatch.setattr(jev.time, "monotonic", lambda: clock[0])


def test_529_retries_stop_when_retry_after_exceeds_remaining_budget(monkeypatch):
    clock = [100.0]
    client = _BusyJev()
    _reset_breaker(monkeypatch, clock)
    monkeypatch.setattr(jev, "_http_client", lambda: client)

    start = time.perf_counter()
    result = jev.jev_safety_check("hello", timeout_s=0.1)

    assert time.perf_counter() - start < 0.5
    assert result["unavailable"] is True
    assert result["failure"] == "http:529"
    assert client.calls == 1


def test_circuit_opens_after_three_transient_failures_and_closes_after_30s(
    monkeypatch, caplog
):
    caplog.set_level("INFO", logger="aurix.jev")
    clock = [100.0]
    client = _BusyJev()
    _reset_breaker(monkeypatch, clock)
    monkeypatch.setattr(jev, "_http_client", lambda: client)

    for _ in range(3):
        jev.jev_safety_check("hello", timeout_s=0.1)

    start = time.perf_counter()
    status, reason = check_safety("hello", timeout_s=0.1)

    assert time.perf_counter() - start < 0.5
    assert status is Status.REFUSED
    assert reason == "JEV busy (circuit open)"
    assert client.calls == 3
    assert sum("JEV circuit opened" in record.getMessage() for record in caplog.records) == 1

    clock[0] += 30.1
    assert jev._breaker_is_open() is False
    assert sum("JEV circuit closed" in record.getMessage() for record in caplog.records) == 1


class _CriticReplyClient:
    def __init__(self, status_code, body=None) -> None:
        self.status_code = status_code
        self.body = body or {}

    def post(self, url, **kwargs):
        return httpx.Response(
            self.status_code,
            json=self.body,
            request=httpx.Request("POST", url),
        )


def _answer_with_critic(monkeypatch, status_code, body=None):
    client = _CriticReplyClient(status_code, body)
    monkeypatch.setattr(jev, "JEV_API_KEY", "offline-test-key")
    monkeypatch.setattr(jev, "JEV_RETRY_MAX", 0)
    monkeypatch.setattr(jev, "_BREAKER_FAILURES", 0)
    monkeypatch.setattr(jev, "_BREAKER_OPEN_UNTIL", 0.0)
    monkeypatch.setattr(jev, "_http_client", lambda: client)
    monkeypatch.setattr(
        docs_agent,
        "chat_json",
        lambda *args, **kwargs: {
            "answer": "The policy allows 20 days.",
            "sources": ["policy.pdf"],
        },
    )
    monkeypatch.setattr(docs_agent, "llm_timeline_detail", lambda _agent: "")
    kb = SimpleNamespace(
        settings=SimpleNamespace(llm_timeout_s=1, docs_top_k=8)
    )
    return docs_agent.answer_docs(
        kb,
        "What does the policy allow?",
        chunks=[{"source": "policy.pdf", "content": "20 days"}],
    )


def test_s13_grounded_answer_is_kept(monkeypatch):
    status, answer, sources = _answer_with_critic(
        monkeypatch,
        200,
        {
            "answers": {
                "is_faithful": {"noul": 0.9},
                "no_hallucination": {"noul": 0.9},
            }
        },
    )

    assert status is Status.OK
    assert "20 days" in answer
    assert sources == ["policy.pdf"]


def test_s13_not_grounded_answer_is_dropped(monkeypatch):
    status, answer, sources = _answer_with_critic(
        monkeypatch,
        200,
        {
            "answers": {
                "is_faithful": {"noul": 0.1},
                "no_hallucination": {"noul": 0.9},
            }
        },
    )

    assert status is Status.OK
    assert answer == ""
    assert sources == ["policy.pdf"]


def test_s13_unavailable_answer_fails_closed(monkeypatch):
    status, answer, sources = _answer_with_critic(
        monkeypatch, 503
    )

    assert status is Status.OK
    assert answer == ""
    assert sources == ["policy.pdf"]

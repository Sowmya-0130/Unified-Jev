from __future__ import annotations

import time
import threading
from types import SimpleNamespace

import httpx
import pytest

import aurix.docs_agent as docs_agent
import aurix.jev as jev
import aurix.llm as llm
from aurix.safety import check_safety
from aurix.router import route_question
from aurix.status import Status
from aurix.pipeline import _s1_with_retry
from aurix.trace import RequestDeadlineExceeded, begin_trace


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
    begin_trace()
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


def test_s13_evidence_selects_numbered_sentence_from_later_chunk():
    chunks = [
        {"source": "policy.pdf", "content": "This document describes a workplace program."}
        for _ in range(8)
    ]
    chunks[6]["content"] = "Eligible employees receive 20 days of paid leave."

    evidence = docs_agent._build_critic_context(
        "The policy provides 20 days of paid leave.",
        chunks,
        ["policy.pdf"],
    )

    assert any("Eligible employees receive 20 days of paid leave." in part for part in evidence)
    assert len(evidence) <= 5
    assert all(len(part) <= 400 for part in evidence)


class _SleepingJev:
    def __init__(self) -> None:
        self.release = threading.Event()

    def post(self, url, **kwargs):
        self.release.wait(60)
        return httpx.Response(
            200,
            json={
                "answers": {
                    "is_toxic": {"noul": 0.0},
                    "has_pii": {"noul": 0.0},
                    "is_injection": {"noul": 0.0},
                    "route": {"choice": "SQL", "confidence": 0.9},
                    "is_faithful": {"noul": 0.9},
                    "no_hallucination": {"noul": 0.9},
                }
            },
            request=httpx.Request("POST", url),
        )


def _install_sleeping_jev(monkeypatch):
    client = _SleepingJev()
    monkeypatch.setattr(jev, "JEV_API_KEY", "offline-test-key")
    monkeypatch.setattr(jev, "JEV_RETRY_MAX", 0)
    monkeypatch.setattr(jev, "_BREAKER_FAILURES", 0)
    monkeypatch.setattr(jev, "_BREAKER_OPEN_UNTIL", 0.0)
    monkeypatch.setattr(jev, "_http_client", lambda: client)
    return client


def test_s1_sleeping_jev_fails_closed_within_budget(monkeypatch):
    client = _install_sleeping_jev(monkeypatch)
    started = time.perf_counter()
    try:
        status, _ = _s1_with_retry("hello", 0.2)
        assert status is Status.REFUSED
        assert time.perf_counter() - started < 1.2
    finally:
        client.release.set()


def test_s4_sleeping_jev_falls_back_to_both_within_budget(monkeypatch):
    client = _install_sleeping_jev(monkeypatch)
    started = time.perf_counter()
    try:
        assert route_question("hello", timeout_s=0.2) == "BOTH"
        assert time.perf_counter() - started < 1.2
    finally:
        client.release.set()


def test_s13_sleeping_jev_drops_answer_within_budget(monkeypatch):
    client = _install_sleeping_jev(monkeypatch)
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
        settings=SimpleNamespace(
            llm_timeout_s=1, safety_timeout_s=0.2, docs_top_k=8
        )
    )
    started = time.perf_counter()
    try:
        status, answer, _ = docs_agent.answer_docs(
            kb,
            "What does the policy allow?",
            chunks=[{"source": "policy.pdf", "content": "20 days"}],
        )
        assert status is Status.OK
        assert answer == ""
        assert time.perf_counter() - started < 1.2
    finally:
        client.release.set()


def test_request_deadline_prevents_starting_an_llm_call(monkeypatch):
    calls = []
    monkeypatch.setattr(
        llm, "_override", lambda **_kwargs: calls.append("called") or {}
    )
    begin_trace(request_deadline_s=0)

    with pytest.raises(RequestDeadlineExceeded):
        llm.chat_json("system", "user", agent="test", timeout_s=1)

    assert calls == []


def test_slow_llm_override_is_bounded_by_call_timeout(monkeypatch):
    release = threading.Event()

    def slow_override(**_kwargs):
        release.wait(60)
        return {}

    monkeypatch.setattr(llm, "_override", slow_override)
    begin_trace()
    started = time.perf_counter()
    try:
        with pytest.raises(TimeoutError):
            llm.chat_json("system", "user", agent="test", timeout_s=0.2)
        assert time.perf_counter() - started < 1.2
    finally:
        release.set()

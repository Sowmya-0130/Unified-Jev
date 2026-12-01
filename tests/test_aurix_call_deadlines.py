from __future__ import annotations

import threading
import time

import pytest

import aurix.db as db
import aurix.embed_store as embed_store
import aurix.pipeline as pipeline
from aurix.status import Status
from aurix.trace import RequestDeadlineExceeded, begin_trace


def test_slow_readonly_query_override_is_bounded(monkeypatch):
    release = threading.Event()

    def slow_query(_sql):
        release.wait(60)
        return []

    monkeypatch.setattr(db, "_Override", slow_query)
    begin_trace()
    started = time.perf_counter()
    try:
        with pytest.raises(TimeoutError):
            db.execute_readonly("SELECT 1", timeout_s=0.2)
        assert time.perf_counter() - started < 1.2
    finally:
        release.set()


def test_request_deadline_prevents_starting_an_embedding_call(monkeypatch):
    calls = []

    class _Embeddings:
        def create(self, **kwargs):
            calls.append(kwargs)
            return None

    class _Client:
        embeddings = _Embeddings()

    monkeypatch.setattr(embed_store, "_CLIENT", _Client())
    monkeypatch.setattr(embed_store, "_MEM", {})
    monkeypatch.setattr(embed_store, "_LOADED", True)
    begin_trace(request_deadline_s=0)

    with pytest.raises(RequestDeadlineExceeded):
        embed_store.embed_many(["question"])

    assert calls == []


def test_pipeline_deadline_includes_cold_runtime_warmup(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(
        pipeline,
        "load_settings",
        lambda: type("Settings", (), {"request_deadline_s": 0.2})(),
    )
    monkeypatch.setattr(pipeline, "runtime_is_warm", lambda: False)
    monkeypatch.setattr(pipeline, "warm_runtime", lambda: release.wait(60))
    started = time.perf_counter()
    try:
        response = pipeline._run_pipeline_inner("question")
        assert response["status"] == Status.ERROR.value
        assert time.perf_counter() - started < 1.2
        assert any(
            step.get("agent") == "Deadline"
            for step in pipeline.get_trace().steps
        )
    finally:
        release.set()

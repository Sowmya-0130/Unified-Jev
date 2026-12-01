from __future__ import annotations

from types import SimpleNamespace

import aurix.dataset_decide as dataset_decide
import aurix.pipeline as pipeline
from aurix.status import Status


def _configure(monkeypatch, *, s1_result, route, run_sql):
    settings = SimpleNamespace(
        safety_timeout_s=1,
        route_timeout_s=1,
        route_low_confidence=0.1,
        data_version="test",
    )
    kb = SimpleNamespace(
        settings=SimpleNamespace(docs_top_k=8, sql_timeout_s=1, llm_timeout_s=1),
        is_internal=lambda _dataset: False,
    )
    decision = SimpleNamespace(
        kind="USE",
        dataset="ds",
        stripped_question="query",
        term=None,
        options=None,
    )
    monkeypatch.setenv("AURIX_SPECULATIVE_SQL", "1")
    monkeypatch.setattr(pipeline, "warm_runtime", lambda: None)
    monkeypatch.setattr(pipeline, "load_settings", lambda: settings)
    monkeypatch.setattr(pipeline, "load_knowledge", lambda: kb)
    monkeypatch.setattr(pipeline, "decide_dataset", lambda *a, **k: decision)
    monkeypatch.setattr(dataset_decide, "_named_dataset", lambda *_a: None)
    monkeypatch.setattr(pipeline, "_s1_with_retry", lambda *_a: s1_result)
    monkeypatch.setattr(pipeline, "_s4_safe", lambda *_a: route)
    monkeypatch.setattr(
        pipeline,
        "generate_sql",
        lambda *_a, **_k: {"sql": "SELECT 1", "_validate": {"ok": True}},
    )
    monkeypatch.setattr(pipeline, "retrieve_docs", lambda *_a, **_k: (0.0, []))
    monkeypatch.setattr(
        pipeline,
        "answer_docs",
        lambda *_a, **_k: (Status.OK, "document answer", ["source.pdf"]),
    )
    monkeypatch.setattr(pipeline, "_run_sql", run_sql)
    pipeline.clear_pipeline_cache()


def test_speculative_sql_is_reused_only_after_s1_allows(monkeypatch):
    allowed = []

    def run_sql(*_args, generated=None, **_kwargs):
        assert allowed
        assert generated is not None
        assert generated[0]["sql"] == "SELECT 1"
        return {"status": Status.OK.value, "answer": "sql answer"}

    _configure(
        monkeypatch,
        s1_result=(None, "ok"),
        route="SQL",
        run_sql=run_sql,
    )
    monkeypatch.setattr(
        pipeline,
        "_s1_with_retry",
        lambda *_args: (allowed.append(True) or None, "ok"),
    )

    result = pipeline._run_pipeline_inner("query", session={"bypass_cache": True})

    assert result["status"] == Status.OK.value


def test_speculative_sql_is_not_executed_when_s1_blocks(monkeypatch):
    def run_sql(*_args, **_kwargs):
        raise AssertionError("SQL execution must not run when S1 blocks")

    _configure(
        monkeypatch,
        s1_result=(Status.REFUSED, "blocked"),
        route="SQL",
        run_sql=run_sql,
    )

    result = pipeline._run_pipeline_inner("query", session={"bypass_cache": True})

    assert result["status"] == Status.REFUSED.value


def test_speculative_sql_is_discarded_when_s4_selects_docs(monkeypatch):
    def run_sql(*_args, **_kwargs):
        raise AssertionError("SQL execution must not run on the docs route")

    _configure(
        monkeypatch,
        s1_result=(None, "ok"),
        route="DOCS",
        run_sql=run_sql,
    )

    result = pipeline._run_pipeline_inner("query", session={"bypass_cache": True})

    assert result["answer"] == "document answer"
    assert any(
        event.get("name") == "speculative_sql_discarded"
        for event in pipeline.get_trace().events
    )


def test_both_route_uses_subquestion_only_after_empty_full_answer(monkeypatch):
    calls = []

    def answer_docs(_kb, question, **_kwargs):
        calls.append(question)
        if question == "query":
            return Status.OK, "", []
        return Status.OK, "subquestion answer", ["source.pdf"]

    def run_sql(*_args, **_kwargs):
        return {
            "status": Status.OK.value,
            "answer": "sql answer",
            "docs_subquestion": "subquestion",
        }

    _configure(
        monkeypatch,
        s1_result=(None, "ok"),
        route="BOTH",
        run_sql=run_sql,
    )
    monkeypatch.setattr(pipeline, "answer_docs", answer_docs)

    result = pipeline._run_pipeline_inner("query", session={"bypass_cache": True})

    assert calls == ["query", "subquestion"]
    assert "subquestion answer" in result["answer"]


def test_both_route_does_not_replace_nonempty_full_answer(monkeypatch):
    calls = []

    def answer_docs(_kb, question, **_kwargs):
        calls.append(question)
        return Status.OK, "full answer", ["source.pdf"]

    def run_sql(*_args, **_kwargs):
        return {
            "status": Status.OK.value,
            "answer": "sql answer",
            "docs_subquestion": "subquestion",
        }

    _configure(
        monkeypatch,
        s1_result=(None, "ok"),
        route="BOTH",
        run_sql=run_sql,
    )
    monkeypatch.setattr(pipeline, "answer_docs", answer_docs)

    result = pipeline._run_pipeline_inner("query", session={"bypass_cache": True})

    assert calls == ["query"]
    assert "full answer" in result["answer"]


def test_both_route_does_not_recriticize_after_s13_rejects(monkeypatch):
    calls = []

    def answer_docs(_kb, question, **_kwargs):
        calls.append(question)
        pipeline.get_trace().mark("docs_s13_fail")
        return Status.OK, "", ["source.pdf"]

    def run_sql(*_args, **_kwargs):
        return {
            "status": Status.OK.value,
            "answer": "sql answer",
            "docs_subquestion": "subquestion",
        }

    _configure(
        monkeypatch,
        s1_result=(None, "ok"),
        route="BOTH",
        run_sql=run_sql,
    )
    monkeypatch.setattr(pipeline, "answer_docs", answer_docs)

    result = pipeline._run_pipeline_inner("query", session={"bypass_cache": True})

    assert calls == ["query"]
    assert result["answer"] == "sql answer"


def test_sql_route_retrieves_docs_before_resolving_ambiguous_dataset(monkeypatch):
    def run_sql(*_args, **_kwargs):
        raise AssertionError("high-confidence document evidence should resolve first")

    _configure(
        monkeypatch,
        s1_result=(None, "ok"),
        route="SQL",
        run_sql=run_sql,
    )

    def choose(_kb, _question, *, docs_score=0.0, semantic_clarify=True, **_kwargs):
        if not semantic_clarify:
            return SimpleNamespace(
                kind="CLARIFY",
                dataset=None,
                stripped_question="query",
                term="ambiguous",
                options=[],
            )
        if docs_score >= 0.6:
            return SimpleNamespace(
                kind="DOCS",
                dataset=None,
                stripped_question="query",
                term=None,
                options=None,
            )
        return SimpleNamespace(
            kind="CLARIFY",
            dataset=None,
            stripped_question="query",
            term="ambiguous",
            options=[],
        )

    monkeypatch.setattr(pipeline, "decide_dataset", choose)
    monkeypatch.setattr(
        pipeline,
        "retrieve_docs",
        lambda *_args, **_kwargs: (
            0.8,
            [{"source": "document.pdf", "content": "Relevant facts."}],
        ),
    )

    result = pipeline._run_pipeline_inner("question", session={"bypass_cache": True})

    assert result["status"] == Status.OK.value
    assert result["answer"] == "document answer"

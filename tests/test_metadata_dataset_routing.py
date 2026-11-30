import time
from collections import OrderedDict
from concurrent.futures import Future
from pathlib import Path

from aurix.config import load_settings
from aurix.dataset_decide import decide_dataset
from aurix.knowledge import Knowledge, load_knowledge


def test_active_metadata_match_precedes_docs_fallback():
    kb = Knowledge(
        settings=load_settings(),
        datasets={
            "datasets": [
                {
                    "id": "workforce",
                    "name": "Workforce",
                    "tables": [{"schema": "dbo", "name": "staff"}],
                }
            ],
            "out_of_scope_tables": [{"name": "employment tenure"}],
        },
        profiles=[
            {
                "schema": "dbo",
                "name": "staff",
                "columns": [{"name": "tenure_years"}],
            }
        ],
        meanings={
            "dbo.staff": {
                "one_row_means": "One row describes employment tenure for a staff member."
            }
        },
    )

    decision = decide_dataset(kb, "How long is employment tenure?", docs_score=0.99)

    assert decision.kind == "USE"
    assert decision.dataset == "workforce"


def test_explicit_dataset_sql_pick_skips_docs_discovery(monkeypatch):
    import aurix.pipeline as pipeline

    kb = load_knowledge()
    monkeypatch.setattr(pipeline, "warm_runtime", lambda: None)
    monkeypatch.setattr(pipeline, "load_knowledge", lambda: kb)
    monkeypatch.setattr(pipeline, "get_executor", lambda: object())
    monkeypatch.setattr(pipeline, "_s1_with_retry", lambda *_args: (None, ""))
    monkeypatch.setattr(pipeline, "_s4_safe", lambda *_args: "SQL")
    monkeypatch.setattr(pipeline, "_CACHE", OrderedDict())

    def immediate_submit(_pool, fn):
        future = Future()
        future.set_result(fn())
        return future

    monkeypatch.setattr(pipeline, "submit_with_trace", immediate_submit)
    monkeypatch.setattr(
        pipeline,
        "_run_sql",
        lambda _kb, _question, dataset, **_kwargs: {
            "status": "OK",
            "answer": "result",
            "dataset": dataset,
        },
    )
    monkeypatch.setattr(
        pipeline,
        "retrieve_docs",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("explicit SQL selection should not retrieve docs")
        ),
    )

    result = pipeline._run_pipeline_inner(
        "Count the rows",
        session={"dataset_pick": "hr_employees", "bypass_cache": True},
    )

    assert result["status"] == "OK"
    assert result["dataset"] == "hr_employees"


def test_clarify_pick_is_one_shot_across_dataset_followups(monkeypatch):
    import aurix.pipeline as pipeline

    calls = []

    def fake_run(question, *, session=None, **_kwargs):
        dataset_pick = (session or {}).get("dataset_pick")
        calls.append((question, dataset_pick))
        if "stock" in question.lower() and not dataset_pick:
            return {
                "status": "CLARIFY",
                "clarifying_question": "Choose a dataset",
                "options": [
                    {"dataset": "retail_store", "label": "Retail"},
                    {"dataset": "fmcg", "label": "FMCG"},
                ],
            }
        if dataset_pick:
            return {"status": "OK", "answer": "Clarified result", "dataset": dataset_pick}
        decision = decide_dataset(load_knowledge(), question, docs_score=0.0)
        return {
            "status": "OK",
            "answer": "Resolved follow-up",
            "dataset": decision.dataset,
        }

    monkeypatch.setattr(pipeline, "warm_runtime", lambda: None)
    monkeypatch.setattr(pipeline, "run_pipeline", fake_run)

    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "main.py").run(
        timeout=30
    )

    def has_reply(question):
        messages = list(app.session_state.get("messages", []))
        for index in range(len(messages) - 1, -1, -1):
            if (
                messages[index].get("role") == "user"
                and messages[index].get("content") == question
            ):
                return any(m.get("role") == "assistant" for m in messages[index + 1 :])
        return False

    def wait_for(predicate):
        for _ in range(30):
            if predicate():
                return
            time.sleep(0.15)
            app.run(timeout=15)
        assert predicate(), "Streamlit did not render the worker response"

    def submit(question):
        app.chat_input[0].set_value(question)
        app.run(timeout=15)
        wait_for(lambda: has_reply(question))

    submit("How many units are in stock?")
    next(button for button in app.button if button.label == "Retail").click()
    app.run(timeout=15)
    wait_for(
        lambda: len(calls) >= 2
        and calls[-1][1] == "retail_store"
        and has_reply("How many units are in stock?")
    )
    submit("How many Dupont orders are there?")
    submit("How many UBO entities are there?")

    outputs = [
        message.get("output", {})
        for message in app.session_state.get("messages", [])
        if message.get("role") == "assistant"
    ]
    assert [dataset for _, dataset in calls] == [None, "retail_store", None, None]
    assert [output.get("dataset") for output in outputs][-3:] == [
        "retail_store",
        "dupont_email",
        "ubo_ownership",
    ]

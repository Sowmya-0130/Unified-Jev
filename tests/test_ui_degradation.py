from __future__ import annotations

from ui_degradation import degradation_warning, termination_reason


def test_honest_template_warning():
    out = {
        "query_answer": "",
        "llm_answer": "From docs",
        "jev_trace": {"termination": {"reason": "pipeline_sql_honest_template"}},
    }
    w = degradation_warning(out)
    assert w is not None
    assert "database" in w.lower() or "document" in w.lower()


def test_termination_reason_from_nested():
    out = {"jev_trace": {"termination": {"reason": "request_timeout"}}}
    assert termination_reason(out) == "request_timeout"
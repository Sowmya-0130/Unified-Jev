from __future__ import annotations

import json
from pathlib import Path

from ui.feedback_logger import log_feedback
from aurix.llm import attach_usage_to_response, estimate_cost_usd, usage_summary_from_latency


def test_estimate_cost_usd_uses_price_per_1k(monkeypatch):
    from aurix import config as api

    monkeypatch.setattr(api, "AZURE_LLM_PRICE_PER_1K", [0.001, 0.002], raising=False)
    cost = estimate_cost_usd(1000, 500)
    assert abs(cost - (1.0 * 0.001 + 0.5 * 0.002)) < 1e-9


def test_usage_summary_and_attach():
    lat = {
        "llm_tokens": {
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "reasoning_tokens": 0,
            "llm_api_calls": 2,
        }
    }
    summary = usage_summary_from_latency(lat)
    assert summary["prompt_tokens"] == 100
    assert summary["completion_tokens"] == 50
    assert "est_cost_usd" in summary
    resp: dict = {}
    attach_usage_to_response(resp, {"latency": lat})
    assert resp["llm_usage"]["prompt_tokens"] == 100
    assert lat["est_cost_usd"] == resp["llm_usage"]["est_cost_usd"]


def test_log_feedback_writes_jsonl(tmp_path, monkeypatch):
    import ui.feedback_logger as fl

    monkeypatch.setattr(fl, "_feedback_path", lambda: tmp_path / "feedback.jsonl")
    path = log_feedback(
        request_id="req-1",
        question="What is the total for Kevlar Gloves?",
        answer="6405.0",
        feedback_type="👎",
        termination_reason="completed",
    )
    assert path.is_file()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1
    assert rows[0]["feedback_type"] == "not_helpful"
    assert rows[0]["request_id"] == "req-1"
    assert "Kevlar" in rows[0]["question"]

"""Cycle 70: cold-path latency — template Insight, heuristic Intent, probe reasons."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from insight_prompt import prefer_template_insight_first, should_use_insight_llm
from intent_judge import judge_sql_intent
from progress_ui import ORDERED_STAGES, STAGE_CHECKING, USER_PROGRESS_LABELS
from schema_linker import _probe_unavailable_reason, _resolve_probe_fetch


def test_prefer_template_for_simple_not_narrative(monkeypatch):
    # Cycle 79: flag must be off for template-first; preferred=true → Insight first.
    monkeypatch.setattr("API_unified.INSIGHT_LLM_PREFERRED", False, raising=False)
    assert prefer_template_insight_first("How many orders have been placed in total?")
    assert not prefer_template_insight_first("Explain why orders dropped")


def test_insight_llm_off_by_default_for_count(monkeypatch):
    monkeypatch.setattr("API_unified.INSIGHT_LLM_PREFERRED", False, raising=False)
    assert should_use_insight_llm("How many orders have been placed in total?") is False


def test_intent_heuristic_clean_skips_llm():
    """Clean COUNT(*) must not invoke Intent_Judge LLM."""
    q = "How many orders have been placed in total?"
    sql = "SELECT COUNT(*) AS total_orders_placed FROM [dbo].[orders];"
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(q, sql, "schema", use_llm=True)
        llm.assert_not_called()
    assert v.get("is_intent_match") is True
    assert v.get("source") == "heuristic_pass"


def test_intent_how_many_with_sum_still_calls_llm():
    q = "How many orders were placed in 2025?"
    sql = "SELECT SUM(Total_Amount) FROM Orders WHERE YEAR(Order_Date)=2025"
    llm_out = '{"is_valid": false, "reason": "Use COUNT not SUM for how-many"}'
    with (
        patch("intent_judge._run_intent_llm", return_value=llm_out),
        patch("network_wall.run_wall_bounded", side_effect=lambda fn, **kw: fn()),
    ):
        v = judge_sql_intent(q, sql, "schema", use_llm=True)
    assert v.get("is_intent_match") is False


def test_intent_heuristic_still_rejects_missing_entity():
    q = "What is total revenue for Kevlar Gloves in 2025?"
    sql = (
        "SELECT SUM(Total_Amount) AS revenue FROM Orders "
        "WHERE YEAR(Order_Date) = 2025"
    )
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(q, sql, "schema", use_llm=True)
        llm.assert_not_called()
    assert v.get("is_intent_match") is False


def test_probe_reason_codes(monkeypatch):
    monkeypatch.setattr("API_unified.SQL_GROUNDING_LIVE_ENABLED", True, raising=False)
    monkeypatch.setattr("API_unified.ENTITY_EXISTENCE_PROBE_ENABLED", True, raising=False)
    assert (
        _probe_unavailable_reason(
            entities=[], fetch_ok=True, probe_ok=True, hits={}
        )
        == "no_entities"
    )
    assert (
        _probe_unavailable_reason(
            entities=["Kevlar Gloves"],
            fetch_ok=False,
            probe_ok=False,
            hits={},
        )
        == "fetch_unavailable"
    )
    assert (
        _probe_unavailable_reason(
            entities=["Kevlar Gloves"],
            fetch_ok=True,
            probe_ok=True,
            hits={},
        )
        == "no_hits_in_candidates"
    )


def test_resolve_probe_fetch_uses_grounding_flag_only(monkeypatch):
    monkeypatch.setattr("API_unified.SQL_GROUNDING_LIVE_ENABLED", False, raising=False)
    assert _resolve_probe_fetch(None) is None
    monkeypatch.setattr("API_unified.SQL_GROUNDING_LIVE_ENABLED", True, raising=False)

    def _fake_fetch(_sql: str):
        return None

    assert _resolve_probe_fetch(_fake_fetch) is _fake_fetch


def test_progress_includes_checking_stage():
    assert STAGE_CHECKING in ORDERED_STAGES
    assert "Checking" in USER_PROGRESS_LABELS[STAGE_CHECKING]


def test_agent_llm_turn_marks_once():
    from agent_runner import agent_llm_turn

    agent = MagicMock()
    agent.name = "Sql_Generator"
    agent.generate_reply.return_value = '{"sql":"SELECT 1"}'
    sender = MagicMock()
    with (
        patch("agent_runner.mark_agent_transition") as mark,
        patch("jev_trace.reset_segment_clock"),
        patch("llm_retry.call_with_rate_limit_retry", side_effect=lambda fn, **k: fn()),
        patch("network_wall.run_wall_bounded", side_effect=lambda fn, **k: fn()),
        patch("network_wall.network_call_timeout_s", return_value=30.0),
        patch("API_unified.SQL_GENERATOR_TIMEOUT_S", 30.0),
        patch("API_unified.LLM_MAX_CONCURRENT", 2),
    ):
        out = agent_llm_turn(agent, "prompt", sender=sender)
    assert "SELECT" in out or out
    assert mark.call_count == 1


def test_cache_key_normalization_still_works():
    from cache_manager import cache_key

    ver = "v1"
    assert cache_key("What is the total amount?", ver) == cache_key(
        "what is the total amount", ver
    )

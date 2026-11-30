from __future__ import annotations

from cache_manager import cache_key
from insight_prompt import question_wants_llm_insight, should_use_insight_llm
from intent_judge import judge_sql_intent


def test_question_wants_llm_insight_only_for_narrative():
    assert not question_wants_llm_insight("How many orders in 2025?")
    assert question_wants_llm_insight("Explain why revenue dropped in 2025")


def test_should_use_insight_llm_template_first_by_default(monkeypatch):
    """Cycle 70: simple SQL → no Insight LLM unless preferred or narrative."""
    monkeypatch.setattr("API_unified.INSIGHT_LLM_PREFERRED", False, raising=False)
    assert should_use_insight_llm("How many orders in 2025?") is False
    assert should_use_insight_llm("Explain why revenue dropped") is True
    monkeypatch.setattr("API_unified.INSIGHT_LLM_PREFERRED", True, raising=False)
    assert should_use_insight_llm("How many orders in 2025?") is True


def test_intent_entity_must_be_in_where():
    q = "What is total revenue for Kevlar Gloves in 2025?"
    sql = (
        "SELECT SUM(Total_Amount) AS revenue FROM Orders "
        "WHERE YEAR(Order_Date) = 2025"
    )
    v = judge_sql_intent(q, sql, "schema", use_llm=False)
    assert v.get("is_intent_match") is False
    assert "Kevlar" in (v.get("explanation") or "")


def test_cache_key_ignores_punctuation_and_case():
    ver = "v1"
    k1 = cache_key("What is the total amount?", ver)
    k2 = cache_key("what is the total amount", ver)
    assert k1 == k2
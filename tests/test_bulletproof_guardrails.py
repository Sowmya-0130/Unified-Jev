from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

from intent_judge import judge_sql_intent
from network_wall import AgentTurnTimeout, run_wall_bounded
from safety_gate import evaluate_safety


def test_intent_list_query_heuristic_does_not_demand_sum():
    q = "Show all orders with total amount"
    sql = "SELECT Order_Id, Total_Amount FROM Orders"
    v = judge_sql_intent(q, sql, "schema", use_llm=False)
    assert v.get("is_intent_match") is True


def test_intent_semantic_llm_rejects_bad_aggregate():
    q = "How many orders were placed in 2025?"
    sql = "SELECT SUM(Total_Amount) FROM Orders WHERE YEAR(Order_Date)=2025"
    llm_out = '{"is_valid": false, "reason": "Use COUNT not SUM for how-many"}'
    with (
        patch("API_unified.SQL_INTENT_JUDGE_USE_LLM", True),
        patch("intent_judge._run_intent_llm", return_value=llm_out),
        patch("network_wall.run_wall_bounded", side_effect=lambda fn, **kw: fn()),
    ):
        v = judge_sql_intent(q, sql, "schema", use_llm=True)
    assert v.get("is_intent_match") is False
    assert "COUNT" in (v.get("explanation") or "").upper()


def test_intent_semantic_llm_timeout_allows_when_clean():
    """Timeout must not block schema-wide COUNT/list when heuristics are clean."""
    q = "List orders"
    sql = "SELECT * FROM Orders"
    from network_wall import AgentTurnTimeout

    with (
        patch("API_unified.SQL_INTENT_JUDGE_USE_LLM", True),
        patch(
            "network_wall.run_wall_bounded",
            side_effect=AgentTurnTimeout("timeout"),
        ),
    ):
        v = judge_sql_intent(q, sql, "schema", use_llm=True)
    assert v.get("is_intent_match") is True
    # Cycle 70: clean list SQL skips Intent LLM (no timeout path).
    assert v.get("source") in (
        "heuristic_pass",
        "llm_timeout_heuristic_pass",
    )


def test_intent_timeout_rejects_sql_outside_entity_hits():
    q = "What is the total amount for Kevlar Gloves?"
    sql = "SELECT SUM(Amount) FROM [mars].[Mars_Sales_Data] WHERE Product_Name = N'Kevlar Gloves'"
    from network_wall import AgentTurnTimeout

    with (
        patch("API_unified.SQL_INTENT_JUDGE_USE_LLM", True),
        patch(
            "network_wall.run_wall_bounded",
            side_effect=AgentTurnTimeout("timeout"),
        ),
    ):
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=True,
            extracted_entities=["Kevlar Gloves"],
            entity_hit_tables=["[dupoint_email_data].[Orders]"],
        )
    assert v.get("is_intent_match") is False
    fi = (v.get("fix_instruction") or "").lower()
    assert "orders" in fi or "entity hit" in fi
    assert v.get("source") == "heuristic_entity_hit_table"


def test_run_wall_bounded_raises_within_budget():
    def _slow():
        time.sleep(10)
        return "late"

    t0 = time.perf_counter()
    with patch("network_wall.network_call_timeout_s", return_value=0.05):
        try:
            run_wall_bounded(_slow)
            assert False, "expected timeout"
        except AgentTurnTimeout:
            pass
    assert time.perf_counter() - t0 < 1.5


def test_s1_timeout_source_allows():
    v = evaluate_safety(
        "test question",
        jev={
            "is_toxic": 0.0,
            "is_injection": 0.0,
            "has_pii": 0.0,
            "block": False,
            "source": "s1_timeout_allow",
        },
    )
    assert v.action == "allow"
    assert "s1_timeout_allow" in v.reasons
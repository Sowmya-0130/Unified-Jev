from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from intent_judge import (
    _parse_verdict_json,
    format_intent_repair_prompt,
    judge_sql_intent,
)
from orchestrator import run_sql_path
from request_context import RequestContext
from request_state import reset_sql_loop_guard


def test_parse_verdict_json_strips_fences():
    raw = '```json\n{"is_intent_match": false, "explanation": "bad", "fix_instruction": "fix"}\n```'
    v = _parse_verdict_json(raw)
    assert v is not None
    assert v["is_intent_match"] is False
    assert v["explanation"] == "bad"


def test_parse_verdict_json_semantic_is_valid():
    raw = '{"is_valid": false, "reason": "list should not use SUM"}'
    v = _parse_verdict_json(raw)
    assert v is not None
    assert v["is_intent_match"] is False
    assert "SUM" in v["explanation"]


def test_intent_llm_parse_fail_open():
    with (
        patch("API_unified.SQL_INTENT_JUDGE_ENABLED", True),
        patch("API_unified.SQL_INTENT_JUDGE_USE_LLM", True),
        patch("network_wall.run_wall_bounded", side_effect=lambda fn, **kw: fn()),
        patch("intent_judge._run_intent_llm", return_value="not json at all"),
    ):
        v = judge_sql_intent(
            "Revenue?",
            "SELECT 1",
            "schema",
            use_heuristic=False,
            use_llm=True,
        )
    assert v.get("is_intent_match") is True
    assert v.get("source") == "llm_parse_pass_open"


def test_heuristic_missing_time_and_entity():
    q = "What was total revenue for Kevlar Gloves in 2025?"
    sql = "SELECT SUM(Total_Amount) AS revenue FROM dbo.Orders"
    v = judge_sql_intent(q, sql, "schema", use_llm=False)
    assert v.get("is_intent_match") is False
    assert "2025" in (v.get("explanation") or "") or "Kevlar" in (v.get("explanation") or "")


def test_format_intent_repair_prompt_includes_fix():
    reason = format_intent_repair_prompt(
        {
            "explanation": "Missing product filter",
            "fix_instruction": "WHERE Product_Name = 'X'",
        },
        "SELECT 1",
    )
    assert "Missing product filter" in reason
    assert "WHERE Product_Name" in reason


def test_run_sql_path_intent_one_retry_before_execute():
    import aurix_core  # noqa: F401

    reset_sql_loop_guard("intent-1")
    ctx = RequestContext(request_id="intent-1", question="Revenue for Kevlar Gloves in 2025")
    term: dict = {}
    good_sql = (
        "SELECT SUM(Total_Amount) FROM [dupoint_email_data].[Orders] "
        "WHERE Product_Name = N'Kevlar Gloves' AND YEAR(Order_Date) = 2025"
    )
    judge_calls = {"n": 0}
    arch_calls = {"n": 0}

    def _judge(_q, _sql, _schema, **kwargs):
        judge_calls["n"] += 1
        if judge_calls["n"] == 1:
            return {
                "is_intent_match": False,
                "explanation": "No product filter",
                "fix_instruction": "Filter Kevlar Gloves",
            }
        return {"is_intent_match": True}

    def _finish(resp, *, termination_reason=None):
        term["reason"] = termination_reason
        return resp

    def _architect(sql_ctx, *, repair_instruction=""):
        arch_calls["n"] += 1
        sql_ctx.selected_table = "[dupoint_email_data].[Orders]"
        sql_ctx.generated_sql = good_sql
        return {
            "selected_table": sql_ctx.selected_table,
            "sql": good_sql,
            "entity_not_found": False,
            "raw": json.dumps(
                {"selected_table": sql_ctx.selected_table, "sql": good_sql}
            ),
        }

    mocks = {
        "run_validated_sql": MagicMock(return_value=(good_sql, None)),
        "db_execute_query": MagicMock(return_value='[{"revenue": 1}]'),
        "prestaged_schema_block": MagicMock(return_value="schema stub"),
        "append_synthetic_routing": MagicMock(),
        "s7_resolve": MagicMock(return_value={"is_valid": True}),
        "jev_timed": lambda _n, fn: fn(),
    }

    from context_manager import ContextManager

    fake_ctx = ContextManager(
        user_question=ctx.question,
        extracted_entities=["Kevlar Gloves", "2025"],
        schema_ddl="schema stub",
        catalog_context="schema stub",
        linked_table_count=1,
    )
    with (
        patch("intent_judge.judge_sql_intent", side_effect=_judge),
        patch("schema_linker.run_data_architect", side_effect=_architect),
        patch("schema_linker.attach_entity_hit_hints", return_value={}),
        patch("entity_extractor.run_entity_extractor", return_value=["Kevlar Gloves", "2025"]),
        patch("sql_execute_step.run_validated_sql", mocks["run_validated_sql"]),
        patch("aurix_core.db_execute_query", mocks["db_execute_query"]),
        patch("context_manager.ContextManager.build", return_value=fake_ctx),
        patch("request_state.prestaged_schema_block", mocks["prestaged_schema_block"]),
        patch("routing_s4.append_synthetic_routing", mocks["append_synthetic_routing"]),
        patch("jev_client.s7_resolve", mocks["s7_resolve"]),
        patch("jev_trace.jev_timed", mocks["jev_timed"]),
        patch("jev_trace.trace_stdout", MagicMock()),
        patch("jev_trace.event", MagicMock()),
        patch("jev_trace.mark_agent_transition", MagicMock()),
        patch("jev_trace.log_gate_decision", MagicMock()),
        patch("request_state.bump_validation_repair", MagicMock()),
        patch("request_state.take_validation_repairs", return_value=0),
        patch(
            "sql_catalog.get_catalog_readonly",
            MagicMock(return_value=MagicMock()),
        ),
        patch("API_unified.SQL_INTENT_JUDGE_ENABLED", True),
        patch("insight_prompt.should_use_insight_llm", return_value=False),
        patch("aurix_core._emit_template_insight", return_value=True),
    ):
        run_sql_path(ctx, finish=_finish)

    assert judge_calls["n"] >= 1
    assert arch_calls["n"] >= 2  # initial + one auditor repair
    assert mocks["db_execute_query"].call_count == 1


def test_run_sql_path_intent_second_fail_exits_gracefully():
    import aurix_core  # noqa: F401

    reset_sql_loop_guard("intent-2")
    ctx = RequestContext(
        request_id="intent-2",
        question="Revenue for Kevlar Gloves in 2025",
    )
    term: dict = {}
    bad_sql = "SELECT SUM(Total_Amount) FROM Orders"
    judge_calls = {"n": 0}
    arch_calls = {"n": 0}

    def _judge(_q, _sql, _schema, **kwargs):
        judge_calls["n"] += 1
        return {
            "is_intent_match": False,
            "explanation": "Still wrong",
            "fix_instruction": "Fix filters",
        }

    def _finish(resp, *, termination_reason=None):
        term["reason"] = termination_reason
        return resp

    def _architect(sql_ctx, *, repair_instruction=""):
        arch_calls["n"] += 1
        sql_ctx.selected_table = "[dupoint_email_data].[Orders]"
        sql_ctx.generated_sql = bad_sql
        return {
            "selected_table": sql_ctx.selected_table,
            "sql": bad_sql,
            "entity_not_found": False,
            "raw": json.dumps({"selected_table": sql_ctx.selected_table, "sql": bad_sql}),
        }

    mocks = {
        "run_validated_sql": MagicMock(return_value=(bad_sql, None)),
        "db_execute_query": MagicMock(return_value='[{"revenue": 1}]'),
        "prestaged_schema_block": MagicMock(return_value="schema stub"),
        "append_synthetic_routing": MagicMock(),
        "s7_resolve": MagicMock(return_value={"is_valid": True}),
        "jev_timed": lambda _n, fn: fn(),
    }

    from context_manager import ContextManager

    fake_ctx = ContextManager(
        user_question=ctx.question,
        extracted_entities=["Kevlar Gloves"],
        schema_ddl="schema stub",
        catalog_context="schema stub",
        linked_table_count=1,
    )
    with (
        patch("intent_judge.judge_sql_intent", side_effect=_judge),
        patch("schema_linker.run_data_architect", side_effect=_architect),
        patch("schema_linker.attach_entity_hit_hints", return_value={}),
        patch("entity_extractor.run_entity_extractor", return_value=["Kevlar Gloves"]),
        patch("sql_execute_step.run_validated_sql", mocks["run_validated_sql"]),
        patch("aurix_core.db_execute_query", mocks["db_execute_query"]),
        patch("context_manager.ContextManager.build", return_value=fake_ctx),
        patch("request_state.prestaged_schema_block", mocks["prestaged_schema_block"]),
        patch("routing_s4.append_synthetic_routing", mocks["append_synthetic_routing"]),
        patch("jev_client.s7_resolve", mocks["s7_resolve"]),
        patch("jev_trace.jev_timed", mocks["jev_timed"]),
        patch("jev_trace.trace_stdout", MagicMock()),
        patch("jev_trace.event", MagicMock()),
        patch("jev_trace.mark_agent_transition", MagicMock()),
        patch("jev_trace.log_gate_decision", MagicMock()),
        patch("request_state.bump_validation_repair", MagicMock()),
        patch("request_state.take_validation_repairs", return_value=0),
        patch(
            "sql_catalog.get_catalog_readonly",
            MagicMock(return_value=MagicMock()),
        ),
        patch("API_unified.SQL_INTENT_JUDGE_ENABLED", True),
        patch("insight_prompt.should_use_insight_llm", return_value=False),
        patch("aurix_core._emit_template_insight", return_value=True),
    ):
        run_sql_path(ctx, finish=_finish)

    assert judge_calls["n"] == 2
    assert arch_calls["n"] >= 2
    assert mocks["db_execute_query"].call_count == 0
    assert term.get("reason") == "pipeline_sql_honest_template"

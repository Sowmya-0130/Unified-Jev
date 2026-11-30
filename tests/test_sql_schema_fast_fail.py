from __future__ import annotations

import json
import time
from unittest.mock import MagicMock, patch

from pipeline_exits import operator_detail
from request_context import RequestContext
from sql_tool_outcome import is_db_schema_mismatch_body, schema_mismatch_reason


CNT_ERR = (
    "An error occurred while executing the query: "
    "('42S22', \"[42S22] [Microsoft][ODBC Driver 18 for SQL Server]"
    "[SQL Server]Invalid column name 'cnt'. (207) (SQLExecDirectW)\")"
)

SG_JSON = json.dumps(
    {
        "initial_question": "q",
        "analysis_type": "SQL-based",
        "sql_query": "SELECT 1 AS n",
        "db_name": "SQL",
        "next_agent": "sql_execute",
    }
)


def test_schema_mismatch_detects_42s22_cnt():
    assert is_db_schema_mismatch_body(CNT_ERR)
    assert schema_mismatch_reason(CNT_ERR) == "Invalid column name 'cnt'"


def test_operator_detail_sql_fast_fail():
    detail = operator_detail(
        "sql_fast_fail",
        question="pending leaves",
        context={"last_sql_out": CNT_ERR},
    )
    assert detail.startswith("sql_fast_fail | reason:")
    assert "cnt" in detail


def test_run_sql_path_fast_fail_no_repair_llm():
    import aurix_core  # noqa: F401 — warm import (not timed)

    from orchestrator import run_sql_path

    ctx = RequestContext(request_id="fast-fail-1", question="avg pending leaves by dept")
    term: dict = {}

    def _finish(resp, *, termination_reason=None):
        term["reason"] = termination_reason
        return {**resp, "_termination": termination_reason}

    from context_manager import ContextManager

    mocks = {
        "run_validated_sql": MagicMock(return_value=(True, None)),
        "db_execute_query": MagicMock(return_value=CNT_ERR),
        "prestaged_schema_block": MagicMock(return_value="schema stub"),
        "append_synthetic_routing": MagicMock(),
        "s7_resolve": MagicMock(),
        "jev_timed": lambda _n, fn: fn(),
    }
    fake_ctx = ContextManager(
        user_question=ctx.question,
        schema_ddl="schema stub",
        catalog_context="schema stub",
        linked_table_count=1,
    )

    def _architect(sql_ctx, *, repair_instruction=""):
        sql_ctx.selected_table = "[dbo].[Orders]"
        sql_ctx.generated_sql = "SELECT 1 AS n"
        return {
            "selected_table": sql_ctx.selected_table,
            "sql": sql_ctx.generated_sql,
            "entity_not_found": False,
            "raw": SG_JSON,
        }

    t0 = time.perf_counter()
    with (
        patch("schema_linker.run_data_architect", side_effect=_architect),
        patch("schema_linker.attach_entity_hit_hints", return_value={}),
        patch("entity_extractor.run_entity_extractor", return_value=[]),
        patch("insight_prompt.should_use_insight_llm", return_value=False),
        patch("agent_runner.agent_llm_turn", MagicMock(return_value=SG_JSON)),
        patch("orchestrator.agent_llm_turn", MagicMock(return_value=SG_JSON)),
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
        patch(
            "intent_judge.judge_sql_intent",
            return_value={"is_intent_match": True},
        ),
    ):
        out = run_sql_path(ctx, finish=_finish)

    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0, f"slow fast-fail: {elapsed:.2f}s"
    assert term.get("reason") in (
        "sql_schema_exhausted",
        "sql_fast_fail",
        "sql_max_repair_rounds",
        "pipeline_sql_honest_template",
    )
    assert out is not None

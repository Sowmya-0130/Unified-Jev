"""Cycle 72: hard candidates allowlist, empty-table recovery hooks, shape contract."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from question_shape import (
    answer_looks_like_scalar_prose,
    detect_question_shape,
    shape_wants_multi_row,
)


def test_env_defaults_cycle72():
    import API_unified as api

    assert float(api.ENTITY_PROBE_RETRY_WALL_S) == 4.0
    assert int(api.SCHEMA_CANDIDATE_TOP_K) == 8


def test_detect_question_shape_top_n_and_scalar():
    assert detect_question_shape("What are the top 5 products by total order amount?") == "top_n"
    assert shape_wants_multi_row("top_n")
    assert detect_question_shape("How many orders have been placed in total?") == "scalar"
    assert not shape_wants_multi_row("scalar")
    assert answer_looks_like_scalar_prose(
        "Based on the database, the result is **53939.4**."
    )


def test_architect_prompt_has_candidates_must_rule():
    from schema_linker import build_data_architect_prompt

    ctx = SimpleNamespace(
        extracted_entities=["Widget Alpha", "Widget Beta"],
        catalog_context="Table: [s].[t] | Columns: [name] | Rows: 10",
        schema_ddl="",
        entity_hit_block="(none)",
        entity_hit_tables=[],
        entity_table_candidates=["[sales].[orders]", "[sales].[line_items]"],
        grounding_block="",
        chat_history=[],
        user_question="What is the combined amount for Widget Alpha and Widget Beta?",
    )
    with patch(
        "schema_linker.build_entity_table_candidates",
        return_value=["[sales].[orders]", "[sales].[line_items]"],
    ), patch("sql_catalog.get_catalog", side_effect=RuntimeError("no catalog")):
        prompt = build_data_architect_prompt(ctx)
    assert "CANDIDATE TABLES" in prompt
    assert "[sales].[orders]" in prompt
    # Cycle 75: ranked hints (not brittle HARD MUST)
    assert "prefer candidate tables" in prompt.lower()
    assert "ranked hints" in prompt.lower()
    assert "allowlist is HARD" not in prompt


def test_table_in_allowlist_and_outside():
    from schema_linker import table_in_allowlist

    cands = ["[sales].[orders]", "[ops].[shipments]"]
    assert table_in_allowlist("[sales].[orders]", cands)
    assert not table_in_allowlist("[Unified_email].[orders]", cands)


def test_candidate_allowlist_heuristic_rejects_outside_table():
    """Cycle 75: ungrounded shortlist is soft — hard reject only via require=True helper."""
    from intent_judge import _wrong_table_vs_candidates, judge_sql_intent

    q = "What is the combined order amount for Widget Alpha and Widget Beta?"
    sql = (
        "SELECT SUM(Total_Amount) FROM [noise].[orders] "
        "WHERE Product_Name IN (N'Widget Alpha', N'Widget Beta')"
    )
    hard = _wrong_table_vs_candidates(
        sql,
        ["[sales].[orders]", "[sales].[items]"],
        require=True,
    )
    assert hard is not None
    assert hard.get("source") == "heuristic_candidate_allowlist"
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=False,
            extracted_entities=["Widget Alpha", "Widget Beta"],
            entity_hit_tables=[],
            entity_table_candidates=["[sales].[orders]", "[sales].[items]"],
        )
        llm.assert_not_called()
    assert v.get("source") != "heuristic_candidate_allowlist"


def test_collapse_groupby_blocked_for_top_n():
    from sql_deterministic_repair import try_collapse_groupby_scalar

    sql = (
        "SELECT product_name, SUM(amount) AS total FROM t "
        "GROUP BY product_name ORDER BY total DESC"
    )
    q = "What are the top 5 products by total order amount?"
    assert try_collapse_groupby_scalar(sql, q) is None


def test_template_refuses_scalar_prose_for_top_n(monkeypatch):
    monkeypatch.setattr(
        "answer_template._request_question",
        lambda: "What are the top 5 products by total order amount?",
    )
    from answer_template import build_insight_from_sql_result

    # Single numeric column → must refuse (None) for top_n shape.
    payload = '[{"Sum_Total_Amount": 53939.4}]'
    assert build_insight_from_sql_result(payload, "SELECT SUM(x) FROM t") is None

    # Multi-row multi-col → dynamic list prose, not "the result is".
    payload2 = (
        '[{"product_name": "A", "Sum_Total_Amount": 100},'
        ' {"product_name": "B", "Sum_Total_Amount": 90}]'
    )
    out = build_insight_from_sql_result(payload2, "SELECT TOP 5 ...")
    assert out is not None
    qa = str(out.get("query_answer") or "")
    assert "the result is" not in qa.lower()
    assert "A" in qa and "B" in qa


def test_empty_table_repair_hook_present_in_orchestrator():
    text = (Path(__file__).resolve().parents[1] / "orchestrator.py").read_text(
        encoding="utf-8"
    )
    assert "empty_table_repair_used" in text
    assert "searched_tables" in text
    assert "Empty-result table repair" in text
    assert "allowlist_repair_used" in text


def test_no_rows_message_includes_searched_tables():
    from pipeline_exits import apply_exit_fields

    out = apply_exit_fields(
        "pipeline_sql_no_rows",
        question="q",
        context={"searched_tables": ["[a].[t1]", "[b].[t2]"]},
    )
    msg = str(out.get("query_answer") or "")
    assert "[a].[t1]" in msg
    assert "Checked:" in msg


def test_build_entity_table_candidates_catalog_driven():
    from schema_linker import build_entity_table_candidates

    cat = MagicMock()
    cat.tables = [("sales", "orders"), ("noise", "empty"), ("sales", "items")]
    cat.is_shadow_table = MagicMock(return_value=False)
    cat.approx_row_count = MagicMock(
        side_effect=lambda s, t: 0 if t == "empty" else 100
    )
    cat.columns = MagicMock(return_value=["product_name", "total_amount"])
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")

    with (
        patch("schema_linker._probe_columns", return_value=["product_name"]),
        patch("schema_linker._is_catalog_noise", return_value=False),
        patch("schema_linker.tables_mentioned_in_question", return_value=[]),
    ):
        cands = build_entity_table_candidates(
            "combined order amount for Widget Alpha",
            ["Widget Alpha"],
            cat,
            k=4,
        )
    assert cands
    assert all("empty" not in c.lower() for c in cands)

"""Cycle 75: ungrounded Intent soft allowlist + ranked Architect top-K catalog."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import API_unified as api


def test_architect_ungrounded_top_k_default():
    assert int(api.ARCHITECT_UNGBOUNDED_TOP_K) == 40


def test_ungrounded_sql_outside_candidates_not_hard_rejected():
    """Architect may pick correct table outside shortlist when hits empty."""
    from intent_judge import judge_sql_intent

    q = "What is the combined order amount for Widget Alpha?"
    sql = (
        "SELECT SUM([Total_Amount]) AS [Total] "
        "FROM [dupoint_email_data].[Orders] "
        "WHERE LOWER([Product_Name]) = LOWER(N'Widget Alpha')"
    )
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=False,
            extracted_entities=["Widget Alpha"],
            entity_hit_tables=[],
            entity_table_candidates=[
                "[sales].[orders]",
                "[sales].[items]",
            ],
        )
        llm.assert_not_called()
    # Soft prefer only — must NOT fail solely for allowlist miss.
    assert v.get("source") != "heuristic_candidate_allowlist"
    assert v.get("is_intent_match") is True


def test_grounded_hit_miss_still_fails():
    from intent_judge import judge_sql_intent

    q = "Amount for Widget Alpha"
    sql = (
        "SELECT SUM(x) FROM [noise].[orders] "
        "WHERE Product_Name = N'Widget Alpha'"
    )
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=True,
            extracted_entities=["Widget Alpha"],
            entity_hit_tables=["[sales].[orders]"],
            entity_table_candidates=["[sales].[orders]"],
        )
        llm.assert_not_called()
    assert v.get("is_intent_match") is False
    assert v.get("source") == "heuristic_entity_hit_table"


def test_wrong_table_vs_candidates_require_false_is_noop():
    from intent_judge import _wrong_table_vs_candidates

    assert (
        _wrong_table_vs_candidates(
            "SELECT 1 FROM [noise].[orders]",
            ["[sales].[orders]"],
            require=False,
        )
        is None
    )
    assert (
        _wrong_table_vs_candidates(
            "SELECT 1 FROM [noise].[orders]",
            ["[sales].[orders]"],
            require=True,
        )
        is not None
    )


def test_architect_prompt_ranked_topk_when_ungrounded():
    from schema_linker import build_data_architect_prompt

    cat = MagicMock()
    cat.tables = {
        ("sales", "orders"): {"product_name", "amount"},
        ("noise", "junk"): {"x"},
        ("other", "big"): {"y"},
        ("z", "far"): {"z"},
    }
    cat.has_table = MagicMock(return_value=True)
    cat.resolve_table_key = MagicMock(side_effect=lambda s, t: (s, t))
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")
    cat.columns = MagicMock(return_value=["product_name", "amount"])
    cat.approx_row_count = MagicMock(return_value=100)
    cat.is_shadow_table = MagicMock(return_value=False)

    ranked = ["[sales].[orders]", "[other].[big]"]
    with (
        patch("schema_linker._is_catalog_noise", return_value=False),
        patch("schema_linker._all_fk_lines", return_value=[]),
        patch("sql_catalog.get_catalog", return_value=cat),
        patch(
            "schema_linker.build_entity_table_candidates",
            return_value=ranked,
        ),
        patch("schema_linker._architect_ungrounded_top_k", return_value=2),
    ):
        prompt = build_data_architect_prompt(
            SimpleNamespace(
                extracted_entities=["Acme"],
                catalog_context=(
                    "FULL Table: [noise].[junk] | Columns: [x] | Rows: 9\n"
                    "Table: [z].[far] | Columns: [z] | Rows: 1\n"
                    "Table: [sales].[orders] | Columns: [amount] | Rows: 100"
                ),
                schema_ddl="",
                entity_hit_block="(none)",
                entity_hit_tables=[],
                entity_table_candidates=["[sales].[orders]"],
                categorical_samples={},
                grounding_block="",
                chat_history=[],
                user_question="Highest revenue for Acme?",
            )
        )
    assert "RANKED TOP-K DATABASE CATALOG" in prompt
    assert "PRUNED DATABASE CATALOG" not in prompt
    assert "[sales].[orders]" in prompt
    assert "[noise].[junk]" not in prompt
    assert "[z].[far]" not in prompt
    assert "ranked hints" in prompt.lower()
    assert "not a hard lock" in prompt.lower()


def test_cycle75_trace_string_present():
    text = (
        Path(__file__).resolve().parents[1] / "schema_linker.py"
    ).read_text(encoding="utf-8")
    assert "Architect catalog top_k=" in text
    assert "ARCHITECT_UNGBOUNDED_TOP_K" in (
        Path(__file__).resolve().parents[1] / "API_unified.py"
    ).read_text(encoding="utf-8")

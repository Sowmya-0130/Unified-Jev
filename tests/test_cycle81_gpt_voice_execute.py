"""Cycle 81: breakdown fanout, entity-hit soft-pass, S13 truncated, format dims."""
from __future__ import annotations

from unittest.mock import patch

import API_unified as api


def test_cache_epoch_c81():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c81", "c82", "c83", "c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_breakdown_by_document_type_and_fund_category():
    from sql_pipeline import (
        _question_expects_scalar_aggregate,
        question_expects_breakdown,
        validate_sql,
    )
    from sql_catalog import SqlCatalog

    q_fine = "What is the total fine amount by document type?"
    q_avg = "What is the average expense ratio by fund category"
    assert question_expects_breakdown(q_fine)
    assert question_expects_breakdown(q_avg)
    assert not _question_expects_scalar_aggregate(q_fine)
    assert not _question_expects_scalar_aggregate(q_avg)

    cat = SqlCatalog(
        tables={
            ("dbo", "amh_data"): {"document_type", "fine_amount"},
            ("dbo", "aon_mf_sql_data"): {"category", "expenseratio_pct"},
        },
        display_names={
            ("dbo", "amh_data"): ("dbo", "AMH_Data"),
            ("dbo", "aon_mf_sql_data"): ("dbo", "AON_mf_sql_data"),
        },
    )
    sql_fine = (
        "SELECT [document_type], SUM([fine_amount]) AS total_fine "
        "FROM [dbo].[amh_data] GROUP BY [document_type]"
    )
    vr = validate_sql(sql_fine, catalog=cat, question=q_fine)
    assert vr.error_class != "unrequested_fanout", vr.message

    sql_avg = (
        "SELECT [category], AVG([expenseratio_pct]) AS avg_ratio "
        "FROM [dbo].[aon_mf_sql_data] GROUP BY [category]"
    )
    vr2 = validate_sql(sql_avg, catalog=cat, question=q_avg)
    assert vr2.error_class != "unrequested_fanout", vr2.message


def test_scalar_still_rejects_unrequested_groupby():
    from sql_pipeline import validate_sql
    from sql_catalog import SqlCatalog

    cat = SqlCatalog(
        tables={("dbo", "orders"): {"Order_ID", "Total_Amount"}},
        display_names={("dbo", "orders"): ("dbo", "orders")},
    )
    sql = (
        "SELECT Product_Name, SUM(Total_Amount) FROM [dbo].[orders] "
        "GROUP BY Product_Name"
    )
    vr = validate_sql(
        sql,
        catalog=cat,
        question="What is the total order amount?",
    )
    assert not vr.ok
    assert vr.error_class == "unrequested_fanout"


def test_entity_hit_soft_when_sql_already_filters_entity():
    from intent_judge import _wrong_table_vs_entity_hits

    sql = (
        "SELECT AVG(composite_score) FROM [dbo].[Unified_Eval_Data] "
        "WHERE LOWER(analysis_type) = LOWER(N'Both')"
    )
    hits = ["[test_vectorSupport].[FoodReviews]"]
    # Hard path without entity context still fails (legacy).
    assert _wrong_table_vs_entity_hits(sql, hits) is not None
    # Cycle 81: short categorical "Both" + WHERE → soft-pass (don't force FoodReviews).
    assert (
        _wrong_table_vs_entity_hits(
            sql,
            hits,
            extracted_entities=["Both"],
        )
        is None
    )
    # Multi-word product entities stay hard-locked even with WHERE.
    assert (
        _wrong_table_vs_entity_hits(
            "SELECT SUM(x) FROM [noise].[orders] WHERE Product_Name = N'Widget Alpha'",
            ["[sales].[orders]"],
            extracted_entities=["Widget Alpha"],
        )
        is not None
    )


def test_select_output_keeps_department_name_with_budget():
    from answer_template import format_dynamic_answer, select_output_columns

    q = "Which departments have the largest budgets?"
    cols = ["Department_Name", "Department_Budget"]
    selected = select_output_columns(q, cols)
    assert any("name" in c.lower() for c in selected)
    rows = [
        {"Department_Name": "Finance", "Department_Budget": 120000},
        {"Department_Name": "Ops", "Department_Budget": 95000},
    ]
    ans = format_dynamic_answer(q, rows)
    assert "Finance" in ans
    assert "120" in ans.replace(",", "")


def test_scalar_prose_not_based_on_database():
    from answer_template import format_prose_scalar

    ans = format_prose_scalar("How many evaluations failed the RAI check?", 22)
    assert "Based on the database" not in ans
    assert "22" in ans


def test_insight_prompt_mentions_truncation_and_2dp():
    from insight_prompt import build_insight_system_message, INSIGHT_BASE

    assert "2 decimal" in INSIGHT_BASE or "2dp" in INSIGHT_BASE.lower() or "3.93" in INSIGHT_BASE
    msg = build_insight_system_message(
        question="Show all orders",
        executed_sql="SELECT 1",
        result_preview="[]",
        preview_truncated=True,
        preview_shown=20,
        preview_total=100,
    )
    assert "20" in msg and "100" in msg
    assert "truncated" in msg.lower() or "first" in msg.lower()


def test_english_fillers_skip_analytics_nouns():
    from english_fillers import ENGLISH_FUNCTION_WORDS
    from schema_linker import extract_soft_brand_entities
    from unittest.mock import MagicMock

    for tok in ("evaluations", "departments", "expense", "analysis"):
        assert tok in ENGLISH_FUNCTION_WORDS
    cat = MagicMock()
    cat.tables = {("dbo", "Unified_Eval_Data"): {"composite_score"}}
    brands = extract_soft_brand_entities(
        "How many evaluations failed the RAI check?",
        cat,
        samples_map={},
        existing=[],
    )
    assert "evaluations" not in {b.lower() for b in brands}

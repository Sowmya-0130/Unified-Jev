"""Cycle 89: strip SQL-like formula lines from hero answers."""
from __future__ import annotations

from pathlib import Path

import API_unified as api
from answer_template import build_insight_from_sql_result
from insight_prompt import INSIGHT_BASE, build_insight_system_message
from response_ui import DB_SECTION_HEADER, DOC_SECTION_HEADER, format_combined_answer_markdown
from sql_how_calculated import (
    build_formula_line,
    ensure_formula_line,
    parse_aggregate_how,
    strip_formula_lines,
)


def test_cache_epoch_allows_c89():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c87", "c88", "c89", "c90")


def test_parse_avg_composite_both_still_works():
    sql = (
        "SELECT AVG([dbo].[Unified_Eval_Data].[composite_score]) "
        "AS [Average Composite Score] "
        "FROM [dbo].[Unified_Eval_Data] "
        "WHERE LOWER([dbo].[Unified_Eval_Data].[analysis_type]) = LOWER(N'Both');"
    )
    p = parse_aggregate_how(sql)
    assert p is not None
    assert p["agg"] == "AVG"
    formula = build_formula_line(sql)
    assert "AVG(composite_score)" in formula


def test_template_scalar_has_no_formula_line():
    sql = (
        "SELECT AVG([composite_score]) AS avg_score "
        "FROM [dbo].[Unified_Eval_Data] "
        "WHERE LOWER([analysis_type]) = LOWER(N'Both')"
    )
    payload = '[{"avg_score": 0.92}]'
    out = build_insight_from_sql_result(
        payload,
        sql,
        question=(
            "What is the average composite score for evaluations "
            "where the analysis type is Both?"
        ),
    )
    assert out is not None
    qa = str(out.get("query_answer") or "")
    assert "0.92" in qa
    assert "AVG(" not in qa
    assert "COUNT(" not in qa
    assert "How:" not in qa
    assert "filtered to" not in qa.lower()


def test_strip_removes_count_and_sum_formula_lines():
    messy = (
        "There are 12 in total.\n\n"
        "COUNT(*) — count of matching rows filtered to urgency = High\n"
    )
    out = strip_formula_lines(messy)
    assert "12" in out
    assert "COUNT(" not in out
    assert "filtered to" not in out.lower()

    messy2 = (
        "The total order amount is **$10,798.80**.\n\n"
        "SUM(Total_Amount) filtered to Product_Name = Chemical Resistant Boots.\n\n"
        "SUM(Total_Amount) — sum of Total_Amount filtered to Product_Name = Chemical Resistant Boots"
    )
    out2 = ensure_formula_line(messy2, "SELECT SUM([Total_Amount]) FROM t")
    assert "10,798.80" in out2
    assert "SUM(" not in out2
    assert "How:" not in out2


def test_insight_prompt_forbids_formula_lines():
    assert "Do NOT append AVG(...)/SUM(...)/COUNT(...)" in INSIGHT_BASE or (
        "do NOT append AVG/SUM/COUNT" in build_insight_system_message(
            question="avg?",
            executed_sql="SELECT AVG([x]) FROM t",
            result_preview='[{"x":1}]',
        )
    )
    msg = build_insight_system_message(
        question="avg composite Both?",
        executed_sql="SELECT AVG([composite_score]) FROM t WHERE [analysis_type]=N'Both'",
        result_preview='[{"x":0.92}]',
    )
    assert "formula lines" in msg.lower() or "do not append" in msg.lower()


def test_combined_db_section_without_formula():
    db = "There are **12** in total."
    docs = "High-urgency docs need same-day action."
    md = format_combined_answer_markdown(query_answer=db, llm_answer=docs)
    assert DB_SECTION_HEADER in md
    assert DOC_SECTION_HEADER in md
    assert "COUNT(" not in md
    assert "12" in md


def test_orchestrator_strips_formula_after_insight():
    text = Path("orchestrator.py").read_text(encoding="utf-8")
    assert "ensure_formula_line" in text
    assert "strip SQL-like" in text or "Cycle 89" in text

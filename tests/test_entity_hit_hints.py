"""Cycle 65: entity-hit hints steer Architect without hardcoded tables."""
from __future__ import annotations

from intent_judge import judge_sql_intent
from schema_linker import (
    build_data_architect_prompt,
    collect_entity_hits,
    format_entity_hit_block,
)
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_format_entity_hit_block_dynamic():
    hits = {
        "Kevlar Gloves": ["[dupoint_email_data].[Orders]"],
        "Chemical Resistant Boots": ["[dupoint_email_data].[Orders]"],
    }
    block = format_entity_hit_block(
        hits, ["Chemical Resistant Boots", "Kevlar Gloves"]
    )
    assert "Kevlar Gloves" in block
    assert "[dupoint_email_data].[Orders]" in block
    assert "found in:" in block


def test_architect_prompt_includes_entity_hits():
    cat = golden_dupont_catalog()
    from context_manager import ContextManager

    ctx = ContextManager.build(
        "What is the combined order amount for Chemical Resistant Boots and Kevlar Gloves?",
        catalog=cat,
    )
    ctx.extracted_entities = ["Chemical Resistant Boots", "Kevlar Gloves"]
    ctx.entity_hit_block = format_entity_hit_block(
        {
            "Chemical Resistant Boots": ["[dupoint_email_data].[Orders]"],
            "Kevlar Gloves": ["[dupoint_email_data].[Orders]"],
        },
        ctx.extracted_entities,
    )
    prompt = build_data_architect_prompt(ctx)
    assert "ENTITY HIT HINTS" in prompt
    assert "[dupoint_email_data].[Orders]" in prompt
    assert "Combined" in prompt or "combined" in prompt.lower()
    assert "GROUP BY" in prompt


def test_intent_rejects_sql_outside_entity_hit_tables():
    q = "What is the combined order amount for Chemical Resistant Boots and Kevlar Gloves?"
    bad = (
        "SELECT SUM(Total_Sales_Value) FROM [mars].[Mars_Sales_Data] "
        "WHERE Product_Name IN (N'Chemical Resistant Boots', N'Kevlar Gloves')"
    )
    v = judge_sql_intent(
        q,
        bad,
        "schema",
        use_llm=False,
        entity_hit_tables=["[dupoint_email_data].[Orders]"],
    )
    assert v.get("is_intent_match") is False
    assert "Orders" in (v.get("fix_instruction") or "")

    good = (
        "SELECT SUM(Total_Amount) AS Combined FROM [dupoint_email_data].[Orders] "
        "WHERE Product_Name IN (N'Chemical Resistant Boots', N'Kevlar Gloves')"
    )
    v2 = judge_sql_intent(
        q,
        good,
        "schema",
        use_llm=False,
        entity_hit_tables=["[dupoint_email_data].[Orders]"],
    )
    assert v2.get("is_intent_match") is True


def test_collect_entity_hits_with_mock_fetch():
    cat = golden_dupont_catalog()

    def fetch(sql: str):
        class _DF:
            empty = "Orders" not in sql

        return _DF()

    hits, ok = collect_entity_hits(
        ["Kevlar Gloves"],
        cat,
        fetch_fn=fetch,
        question="combined order amount for Kevlar Gloves",
    )
    assert ok is True
    assert "Kevlar Gloves" in hits
    assert any("Orders" in t for t in hits["Kevlar Gloves"])

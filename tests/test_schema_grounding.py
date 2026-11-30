from __future__ import annotations

import pandas as pd

from context_manager import ContextManager
from schema_grounding import (
    build_table_grounding_block,
    verify_entities_in_table,
)
from sql_catalog import TableRef
from sql_generator_prompt import build_context_aware_sql_prompt
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_verify_entity_returns_exact_db_string():
    cat = golden_dupont_catalog()
    ref = TableRef("dupoint_email_data", "orders")

    def _fetch(sql: str):
        assert "Product_Name" in sql
        assert "Kevlar Gloves" in sql or "Chemical" in sql
        return pd.DataFrame([{"entity_value": "Kevlar Gloves"}])

    out = verify_entities_in_table(
        "What is the total amount for Kevlar Gloves?",
        ref,
        cat,
        fetch_fn=_fetch,
    )
    assert out == ["Kevlar Gloves"]


def test_grounding_block_includes_selected_table_and_samples():
    cat = golden_dupont_catalog()
    refs = [TableRef("dupoint_email_data", "orders")]

    def _fetch(sql: str):
        if "entity_value" in sql or "TOP (1)" in sql.upper():
            return pd.DataFrame([{"entity_value": "Chemical Resistant Boots"}])
        return pd.DataFrame(
            [
                {
                    "Product_Name": "Chemical Resistant Boots",
                    "Total_Amount": 10798.8,
                },
                {
                    "Product_Name": "Kevlar Gloves",
                    "Total_Amount": 6405.0,
                },
            ]
        )

    ground = build_table_grounding_block(
        "What is the total amount for Chemical Resistant Boots?",
        refs,
        cat,
        fetch_fn=_fetch,
    )
    assert "[dupoint_email_data].[Orders]" in ground["selected_table"]
    assert "Product_Name" in ground["columns"]
    assert ground["verified_entities"] == ["Chemical Resistant Boots"]
    assert "You are querying the table:" in ground["prompt_block"]
    assert "N'Chemical Resistant Boots'" in ground["prompt_block"]
    assert "Sample rows" in ground["prompt_block"]


def test_context_manager_and_prompt_include_catalog():
    from entity_extractor import run_entity_extractor

    cat = golden_dupont_catalog()
    ctx = ContextManager.build(
        "What is the total amount spent on Kevlar Gloves?",
        catalog=cat,
        top_k=1,
    )
    run_entity_extractor(ctx, use_llm=False)
    assert ctx.catalog_context
    assert "[dupoint_email_data].[Orders]" in ctx.catalog_context
    assert "Rows:" in ctx.catalog_context
    assert ctx.entity_not_found is False
    prompt = build_context_aware_sql_prompt(
        user_question=ctx.user_question,
        extracted_entities=ctx.extracted_entities,
        schema_ddl=ctx.schema_ddl,
        grounding_block=ctx.grounding_block,
        catalog_context=ctx.catalog_context,
    )
    assert "Senior Data Engineer" in prompt
    assert "[dupoint_email_data].[Orders]" in prompt
    assert any("Kevlar" in e for e in ctx.extracted_entities)

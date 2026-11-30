"""Cycle 57: LLM catalog selection — entity extract only (no DB verify gate)."""
from __future__ import annotations

from context_manager import ContextManager
from entity_extractor import extract_entities
from schema_linker import build_catalog_context, link_schema
from sql_generator_prompt import build_context_aware_sql_prompt
from sql_catalog import SqlCatalog
from tests.fixtures.catalog_golden import golden_dupont_catalog


def _catalog_orders_and_mars() -> SqlCatalog:
    base = golden_dupont_catalog()
    tables = dict(base.tables)
    display = dict(base.display_names)
    tables[("mars", "mars_sales_data")] = {
        "Product_Name",
        "Amount",
        "Sale_Date",
    }
    display[("mars", "mars_sales_data")] = ("mars", "Mars_Sales_Data")
    row_counts = dict(base.row_counts)
    row_counts[("mars", "mars_sales_data")] = 0
    return SqlCatalog(
        tables=tables,
        display_names=display,
        column_types=dict(base.column_types),
        row_counts=row_counts,
        join_edges=list(base.join_edges),
    )


def test_extract_entities_splits_compound_products():
    q = "What is the combined order amount for Chemical Resistant Boots and Kevlar Gloves?"
    ents = extract_entities(q)
    low = {e.lower() for e in ents}
    assert "chemical resistant boots" in low
    assert "kevlar gloves" in low


def test_extract_entities_stops_before_table_and_time_cues():
    q = (
        "What is the total Total_Amount for Chemical Resistant Boots and Kevlar Gloves "
        "orders in dupoint email data Orders in the last 2 months?"
    )
    ents = extract_entities(q)
    low = {e.lower() for e in ents}
    assert "chemical resistant boots" in low
    assert "kevlar gloves" in low
    assert not any("dupoint" in e or "last 2" in e for e in low)


def test_link_schema_never_entity_not_found():
    """Python must not block SQL — LLM decides if entities exist."""
    cat = _catalog_orders_and_mars()
    q = "What is the total for XYZ fake product?"
    result = link_schema(q, k=2, catalog=cat)
    assert result.entity_not_found is False
    assert result.catalog_context
    assert "Orders" in result.catalog_context or "orders" in result.catalog_context.lower()

    ctx = ContextManager.build(q, catalog=cat, top_k=1)
    assert ctx.entity_not_found is False
    assert ctx.linked_table_count >= 1
    assert ctx.catalog_context


def test_senior_de_prompt_uses_full_catalog():
    cat = _catalog_orders_and_mars()
    catalog = build_catalog_context(cat)
    prompt = build_context_aware_sql_prompt(
        user_question="combined order amount for Chemical Resistant Boots and Kevlar Gloves",
        extracted_entities=["Chemical Resistant Boots", "Kevlar Gloves"],
        schema_ddl="",
        catalog_context=catalog,
    )
    assert "Senior Data Engineer" in prompt
    assert "[dupoint_email_data].[Orders]" in prompt
    assert "Rows:" in prompt
    assert "Chemical Resistant Boots" in prompt
    assert (
        "ENTITY HIT" in prompt
        or "exact table" in prompt.lower()
        or "prefer entity hit" in prompt.lower()
    )

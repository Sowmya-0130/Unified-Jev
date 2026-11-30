from __future__ import annotations

from unittest.mock import patch

from schema_linker import build_catalog_context, linked_schema_ddl_block
from sql_catalog import SqlCatalog
from tests.fixtures.catalog_golden import golden_dupont_catalog


def _catalog_with_expenses_trap() -> SqlCatalog:
    """Orders has Product_Name; di.expenses has amount columns but no product name."""
    base = golden_dupont_catalog()
    tables = dict(base.tables)
    display = dict(base.display_names)
    tables[("di", "expenses")] = {
        "Expense_Id",
        "Total_Amount",
        "Expense_Date",
        "Category",
    }
    display[("di", "expenses")] = ("di", "expenses")
    row_counts = dict(base.row_counts)
    row_counts[("di", "expenses")] = 500
    return SqlCatalog(
        tables=tables,
        display_names=display,
        column_types=dict(base.column_types),
        row_counts=row_counts,
        join_edges=list(base.join_edges),
    )


def test_catalog_context_includes_orders_and_row_counts():
    cat = _catalog_with_expenses_trap()
    ctx = build_catalog_context(cat)
    assert "[dupoint_email_data].[Orders]" in ctx
    assert "Product_Name" in ctx
    assert "Rows:" in ctx
    assert "expenses" in ctx.lower()


def test_schema_linker_logs_catalog_handoff():
    cat = _catalog_with_expenses_trap()
    q = "What is the total amount for Kevlar Gloves?"
    logs: list[str] = []
    with patch("jev_trace.trace_stdout", side_effect=lambda m: logs.append(str(m))):
        linked_schema_ddl_block(q, k=1, catalog=cat)
    assert any("Catalog Context → Sql_Generator" in m for m in logs)


def test_catalog_includes_empty_and_dense_product_tables():
    """LLM sees both; empty Mars still listed with Rows: 0."""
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
    cat = SqlCatalog(
        tables=tables,
        display_names=display,
        column_types=dict(base.column_types),
        row_counts=row_counts,
        join_edges=list(base.join_edges),
    )
    ctx = build_catalog_context(cat)
    assert "[dupoint_email_data].[Orders]" in ctx
    assert "[mars].[Mars_Sales_Data]" in ctx or "mars" in ctx.lower()
    assert "Rows: 0" in ctx

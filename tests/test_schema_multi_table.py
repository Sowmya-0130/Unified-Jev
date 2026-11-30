from __future__ import annotations

from schema_linker import build_catalog_context, linked_schema_block, linked_schema_ddl_block
from sql_catalog import _format_sql_server_type
from sql_execute_step import extract_sql_from_text, parse_sql_generator_query
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_product_amount_catalog_includes_dupont_orders():
    cat = golden_dupont_catalog()
    q = "What is the total amount for Chemical Resistant Boots?"
    ddl = linked_schema_ddl_block(q, k=2, catalog=cat)
    assert "[dupoint_email_data].[Orders]" in ddl
    assert "Product_Name" in ddl
    assert "NVARCHAR" in ddl
    # Full catalog: every table is listed for the LLM.
    assert ddl.count("CREATE TABLE") >= 1


def test_top_customers_catalog_includes_orders_customers_and_fk():
    cat = golden_dupont_catalog()
    q = "Top 5 customers by total order value"
    ctx = build_catalog_context(cat)
    assert "[dbo].[customers]" in ctx
    assert "[dbo].[orders]" in ctx or "orders" in ctx.lower()
    assert "Foreign Keys" in ctx
    assert "customer_id" in ctx
    assert "JOIN" in ctx
    block = linked_schema_block(q, k=2, catalog=cat)
    assert "do NOT invent joins" in block


def test_format_sql_server_type_nvarchar_and_decimal():
    assert _format_sql_server_type("nvarchar", max_length=510, precision=0, scale=0) == "NVARCHAR(255)"
    assert _format_sql_server_type("decimal", max_length=17, precision=18, scale=2) == "DECIMAL(18,2)"
    assert _format_sql_server_type("int", max_length=4, precision=10, scale=0) == "INT"


def test_extract_sql_from_fence():
    msg = "Sure.\n```sql\nSELECT SUM(Total_Amount) FROM [dupoint_email_data].[Orders]\n```\n"
    sql = extract_sql_from_text(msg)
    assert sql is not None
    assert "SELECT SUM(Total_Amount)" in sql
    assert parse_sql_generator_query(msg) == sql


def test_extract_sql_from_plain_select():
    msg = "Here you go: SELECT customer_name FROM [dbo].[customers] WHERE region = N'Europe'"
    sql = extract_sql_from_text(msg)
    assert sql is not None
    assert sql.upper().startswith("SELECT")
    assert "[dbo].[customers]" in sql


def test_extract_sql_from_json_still_works():
    msg = '{"sql_query": "SELECT 1 AS n", "next_agent": "sql_execute"}'
    assert parse_sql_generator_query(msg) == "SELECT 1 AS n"

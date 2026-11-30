from __future__ import annotations

from schema_linker import linked_schema_block, linked_schema_ddl_block
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_sql_prompt_contains_create_table_ddl():
    cat = golden_dupont_catalog()
    q = "List top 5 product names by total amount in dupoint email data Orders"
    ddl = linked_schema_ddl_block(q, k=4, catalog=cat)
    assert "CREATE TABLE" in ddl
    assert "Product_Name" in ddl
    block = linked_schema_block(q, k=4, catalog=cat)
    assert "Exact schema DDL" in block or "Database Catalog" in block
    assert "[dupoint_email_data].[Orders]" in block

from __future__ import annotations

from context_manager import ContextManager, extract_entities
from intent_judge import _build_semantic_audit_prompt, format_intent_repair_prompt
from sql_generator_prompt import build_context_aware_sql_prompt, build_guided_repair_prompt
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_extract_entities_keeps_product_and_year():
    ents = extract_entities("What is the total amount for Kevlar Gloves in 2025?")
    assert any("Kevlar" in e for e in ents)
    assert "2025" in ents


def test_context_manager_full_catalog():
    cat = golden_dupont_catalog()
    ctx = ContextManager.build(
        "What is the total amount for Kevlar Gloves in dupoint email data Orders?",
        catalog=cat,
        top_k=1,
    )
    assert ctx.linked_table_count >= 1
    assert ctx.schema_ddl.count("CREATE TABLE") >= 1
    assert "[dupoint_email_data].[Orders]" in ctx.schema_ddl
    assert ctx.catalog_context
    assert "Rows:" in ctx.catalog_context
    assert ctx.full_catalog.get("table_count", 0) >= 1
    assert ctx.entity_not_found is False


def test_context_aware_sql_prompt_includes_entities_and_schema():
    prompt = build_context_aware_sql_prompt(
        user_question="What is the total amount for Kevlar Gloves?",
        extracted_entities=["Kevlar Gloves"],
        schema_ddl="CREATE TABLE [dbo].[Orders] ([Total_Amount] DECIMAL);",
        catalog_context=(
            "Table: [dbo].[Orders] | Columns: Total_Amount, Product_Name | Rows: 20"
        ),
    )
    assert "Kevlar Gloves" in prompt
    assert "Senior Data Engineer" in prompt
    assert "[dbo].[Orders]" in prompt
    assert "N'...'" in prompt or "N'…'" in prompt or "Database String Rules" in prompt
    assert "Do NOT invent" in prompt or "do NOT invent" in prompt


def test_guided_repair_feedback_bus_prompt():
    prompt = build_guided_repair_prompt(
        reason="Missing filter",
        schema_ddl="CREATE TABLE [dbo].[Orders] ([Product_Name] NVARCHAR(255));",
        user_question="total for Kevlar Gloves",
        extracted_entities=["Kevlar Gloves"],
        rejected_sql="SELECT SUM(Total_Amount) FROM Orders",
    )
    assert "Your previous SQL failed. Reason: Missing filter." in prompt
    assert "Rewrite using this schema:" in prompt
    assert "```sql" in prompt


def test_intent_auditor_prompt_uses_schema():
    p = _build_semantic_audit_prompt(
        "total for Kevlar Gloves",
        "SELECT SUM(Total_Amount) FROM Orders",
        "CREATE TABLE Orders (Product_Name NVARCHAR(255))",
        extracted_entities=["Kevlar Gloves"],
    )
    assert "Data Auditor" in p
    assert "is_valid" in p
    assert "Product_Name" in p
    assert "Kevlar Gloves" in p
    assert "fix_instruction" in p


def test_feedback_bus_reason_string():
    reason = format_intent_repair_prompt(
        {"explanation": "Missing filter", "fix_instruction": "Add WHERE Product_Name"},
        "SELECT 1",
    )
    assert "Missing filter" in reason
    assert "WHERE Product_Name" in reason

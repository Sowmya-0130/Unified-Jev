"""Cycle 79: Auditor must not force tables from English vocab; Insight preferred; soft brand."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import API_unified as api


ROOT = Path(__file__).resolve().parents[1]


def test_cache_epoch_c79():
    # c80 supersedes; c79 still acceptable if env pinned.
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c79", "c80", "c81", "c82", "c83", "c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_vocab_products_does_not_force_wrong_table():
    """
    Live 986c0cd1acdd: 'top 5 products by amount' + Orders SQL must NOT emit
    heuristic_wrong_table forcing [dbo].[products].
    """
    from intent_judge import _wrong_table_vs_linker

    q = "What are the top 5 products by total order amount?"
    sql = (
        "SELECT TOP (5) [Intellitag_data].[Orders].[Product_Name] AS Product_Name, "
        "SUM([Intellitag_data].[Orders].[Total_Amount]) AS Total_Order_Amount "
        "FROM [Intellitag_data].[Orders] "
        "GROUP BY [Intellitag_data].[Orders].[Product_Name] "
        "ORDER BY Total_Order_Amount DESC"
    )

    class _Ref:
        def __init__(self, schema: str, name: str):
            self.schema = schema
            self.name = name

        def key(self):
            return (self.schema.lower(), self.name.lower())

    products_ref = _Ref("dbo", "products")
    cat = MagicMock()
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")

    with (
        patch("schema_linker.linked_table_refs", return_value=[products_ref]),
        patch("sql_catalog.get_catalog_readonly", return_value=cat),
    ):
        assert _wrong_table_vs_linker(q, sql) is None


def test_explicit_bracketed_table_still_forces_when_sql_mismatches():
    """Grounded explicit [schema].[table] in the question may still rewrite."""
    from intent_judge import _wrong_table_vs_linker, _question_explicitly_names_ref

    q = "Run this against [sales].[Products] only — list prices"
    assert _question_explicitly_names_ref(q, "sales", "Products") is True

    class _Ref:
        def __init__(self, schema: str, name: str):
            self.schema = schema
            self.name = name

        def key(self):
            return (self.schema.lower(), self.name.lower())

    ref = _Ref("sales", "Products")
    cat = MagicMock()
    cat.bracketed = MagicMock(return_value="[sales].[Products]")
    sql = "SELECT SUM(Total_Amount) FROM [other].[Orders]"
    with (
        patch("schema_linker.linked_table_refs", return_value=[ref]),
        patch("sql_catalog.get_catalog_readonly", return_value=cat),
    ):
        v = _wrong_table_vs_linker(q, sql)
    assert v is not None
    assert v.get("source") == "heuristic_wrong_table"
    assert "products" in (v.get("fix_instruction") or "").lower()


def test_normalize_injected_customer_info_does_not_force():
    """
    Live 91ada6780f73: normalize used to append Customer_info into sql_question;
    even if linker returns it, vocab/non-explicit must not hard-rewrite Orders SQL.
    """
    from intent_judge import _wrong_table_vs_linker

    # Simulated poisoned normalized question (pre-fix expand behavior).
    q = (
        "Which dupoint product has generated the highest total revenue? "
        "dupoint_email_data Customer_info"
    )
    sql = (
        "SELECT TOP (1) [dupoint_email_data].[Orders].[Product_Name], "
        "SUM([dupoint_email_data].[Orders].[Total_Amount]) AS Total_Revenue "
        "FROM [dupoint_email_data].[Orders] "
        "GROUP BY [dupoint_email_data].[Orders].[Product_Name] "
        "ORDER BY Total_Revenue DESC"
    )

    class _Ref:
        def __init__(self, schema: str, name: str):
            self.schema = schema
            self.name = name

        def key(self):
            return (self.schema.lower(), self.name.lower())

    cust = _Ref("dupoint_email_data", "Customer_info")
    cat = MagicMock()
    cat.bracketed = MagicMock(return_value="[dupoint_email_data].[Customer_info]")
    with (
        patch("schema_linker.linked_table_refs", return_value=[cust]),
        patch("sql_catalog.get_catalog_readonly", return_value=cat),
    ):
        # Customer_info is not a pure vocab token, but user never explicitly
        # bracket-named it; schema frag alone + injected table must not force.
        # Table token "customer"/"info" are vocab pieces → explicit=False.
        assert _wrong_table_vs_linker(q, sql) is None


def test_entity_hit_wrong_table_still_fires():
    """Do not regress Cycle 65/72 grounded entity-hit lock."""
    from intent_judge import _wrong_table_vs_entity_hits

    sql = "SELECT COUNT(*) FROM [mars].[Mars_Sales_Data]"
    hits = ["[dupoint_email_data].[Orders]"]
    v = _wrong_table_vs_entity_hits(sql, hits)
    assert v is not None
    assert v.get("source") == "heuristic_entity_hit_table"


def test_expand_from_catalog_does_not_append_unmentioned_table():
    from question_sql_normalize import _expand_from_catalog

    cat = MagicMock()
    cat.tables = {
        ("dupoint_email_data", "Customer_info"): {"Customer_Name"},
        ("dupoint_email_data", "Orders"): {"Product_Name", "Total_Amount"},
    }
    cat.display_names = {
        ("dupoint_email_data", "Customer_info"): ("dupoint_email_data", "Customer_info"),
        ("dupoint_email_data", "Orders"): ("dupoint_email_data", "Orders"),
    }
    cat.columns = MagicMock(
        side_effect=lambda s, t: (
            {"Product_Name", "Total_Amount"} if t == "Orders" else {"Customer_Name"}
        )
    )
    # After typo rewrite Dupont→dupoint, schema signals — must NOT inject Customer_info.
    out = _expand_from_catalog(
        "Which dupoint product has generated the highest total revenue?", cat
    )
    assert "Customer_info" not in out
    assert "dupoint_email_data" in out.lower() or "dupoint" in out.lower()


def test_soft_brand_matches_lowercase_after_normalize():
    """ProperNoun-only missed lowercase 'dupont' after normalize rewrite."""
    from schema_linker import extract_soft_brand_entities

    cat = MagicMock()
    cat.tables = {("dupoint_email_data", "Orders"): {"Product_Name", "Total_Amount"}}
    # Capitalized (original user text)
    brands_cap = extract_soft_brand_entities(
        "Which Dupont product has generated the highest total revenue?",
        cat,
        samples_map={},
        existing=[],
    )
    assert any(b.lower() == "dupont" for b in brands_cap)
    # Lowercased (post-normalize path)
    brands_low = extract_soft_brand_entities(
        "Which dupont product has generated the highest total revenue?",
        cat,
        samples_map={},
        existing=[],
    )
    assert any(b.lower() == "dupont" for b in brands_low)


def test_prefer_template_respects_insight_llm_preferred(monkeypatch):
    from insight_prompt import prefer_template_insight_first, should_use_insight_llm

    monkeypatch.setattr("API_unified.INSIGHT_LLM_PREFERRED", True, raising=False)
    q = "What are the top 5 products by total order amount?"
    assert prefer_template_insight_first(q) is False
    assert should_use_insight_llm(q) is True

    monkeypatch.setattr("API_unified.INSIGHT_LLM_PREFERRED", False, raising=False)
    assert prefer_template_insight_first(q) is True
    assert should_use_insight_llm(q) is False
    # Narrative still prefers LLM path (not template-first)
    assert prefer_template_insight_first("Explain why orders dropped") is False


def test_cycle78_soft_merge_still_present():
    text = (ROOT / "orchestrator.py").read_text(encoding="utf-8")
    assert "Allowlist soft-merge (ungrounded)" in text
    assert "no hard repair/pin" in text

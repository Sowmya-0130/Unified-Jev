"""Cycle 80: soft-brand must not treat grammar words as entities; no WHERE force."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import API_unified as api


def test_cache_epoch_c80():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c80", "c81", "c82", "c83", "c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_soft_brand_ignores_been_in_have_been_placed():
    from schema_linker import extract_soft_brand_entities

    cat = MagicMock()
    # Noise fragments that previously could match via s⊂key (ben/bee/een ⊂ been).
    cat.tables = {
        ("dupoint_email_data", "Orders"): {"Product_Name", "Total_Amount"},
        ("ben_data", "Orders"): {"Product_Name"},
        ("bee_warehouse", "Items"): {"Item_Name"},
    }
    q = "How many orders have been placed in total?"
    brands = extract_soft_brand_entities(q, cat, samples_map={}, existing=[])
    lower = {b.lower() for b in brands}
    assert "been" not in lower
    assert "have" not in lower
    assert "placed" not in lower
    assert "many" not in lower


def test_soft_brand_still_matches_dupont_case_insensitive():
    from schema_linker import extract_soft_brand_entities

    cat = MagicMock()
    cat.tables = {("dupoint_email_data", "Orders"): {"Product_Name", "Total_Amount"}}
    brands_cap = extract_soft_brand_entities(
        "Which Dupont product has generated the highest total revenue?",
        cat,
        samples_map={},
        existing=[],
    )
    assert any(b.lower() == "dupont" for b in brands_cap)
    brands_low = extract_soft_brand_entities(
        "Which dupont product has generated the highest total revenue?",
        cat,
        samples_map={},
        existing=[],
    )
    assert any(b.lower() == "dupont" for b in brands_low)


def test_substring_short_fragment_does_not_match_been():
    """Catalog fragment 'ben'/'bee' must not make 'been' a soft brand."""
    from schema_linker import extract_soft_brand_entities

    cat = MagicMock()
    cat.tables = {
        ("ben_schema", "bee_table"): {"col"},
    }
    brands = extract_soft_brand_entities(
        "How many orders have been placed in total?",
        cat,
        samples_map={},
        existing=[],
    )
    assert "been" not in {b.lower() for b in brands}


def test_auditor_does_not_force_where_for_been_entity():
    """Even if 'been' sneaks into entities, filler/skip must not force WHERE."""
    from intent_judge import judge_sql_intent

    q = "How many orders have been placed in total?"
    sql = (
        "SELECT COUNT(DISTINCT [Order_ID]) AS Total_Orders "
        "FROM [Unified_email].[orders];"
    )
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=False,
            extracted_entities=["been"],
        )
        llm.assert_not_called()
    assert v.get("is_intent_match") is True
    assert v.get("source") != "heuristic_entity"

    # Explicit skip list also blocks (Lock B signal).
    with patch("intent_judge._run_intent_llm") as llm:
        v2 = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=False,
            extracted_entities=["been"],
            skip_where_entities=["been"],
        )
        llm.assert_not_called()
    assert v2.get("is_intent_match") is True


def test_grounded_entity_where_still_required():
    from intent_judge import judge_sql_intent

    q = "What is total revenue for Kevlar Gloves in 2025?"
    sql = (
        "SELECT SUM(Total_Amount) AS revenue FROM Orders "
        "WHERE YEAR(Order_Date) = 2025"
    )
    v = judge_sql_intent(
        q,
        sql,
        "schema",
        use_llm=False,
        extracted_entities=["Kevlar Gloves"],
    )
    assert v.get("is_intent_match") is False
    assert "Kevlar" in (v.get("explanation") or "")


def test_english_function_words_shared():
    from english_fillers import ENGLISH_FUNCTION_WORDS
    from intent_judge import _ENTITY_FILLER
    from schema_linker import _SOFT_BRAND_SKIP

    for tok in ("been", "being", "have", "placed", "many"):
        assert tok in ENGLISH_FUNCTION_WORDS
        assert tok in _SOFT_BRAND_SKIP
        assert tok in _ENTITY_FILLER

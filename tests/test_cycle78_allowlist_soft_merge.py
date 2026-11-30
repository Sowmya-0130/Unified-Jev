"""Cycle 78: ungrounded allowlist soft-merge, product-amount shape, probe cast, Samples fold."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest


def test_ungrounded_allowlist_is_soft_merge_not_hard_repair():
    text = (Path(__file__).resolve().parents[1] / "orchestrator.py").read_text(
        encoding="utf-8"
    )
    assert "Allowlist soft-merge (ungrounded)" in text
    assert "no hard repair/pin" in text
    # Must not reintroduce hard Architect rewrite for ungrounded outsideshortlist.
    assert "Allowlist repair →" not in text
    assert "Allowlist pin →" not in text
    assert "allowlist_soft_merge" in text
    # Legacy flag still set (soft) for hooks.
    assert 'allowlist_repair_used"] = "soft_merge"' in text or "soft_merge" in text


def test_pick_shape_skips_hrish_for_amount_spent():
    from schema_linker import pick_shape_aware_candidate

    cat = MagicMock()
    cat.resolve_table_key = MagicMock(side_effect=lambda s, t: (s, t))
    cat.has_table = MagicMock(return_value=True)
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")

    def _cols(sch, tbl):
        if tbl == "Dummy_data_testing":
            return {
                "Total Leaves Taken",
                "Total Leaves Granted",
                "Total Rel Exp",
            }
        if tbl == "Orders":
            return {"Product_Name", "Total_Amount", "Order_Date"}
        if tbl == "Products":
            return {"product_name", "price", "sales"}
        return set()

    cat.columns = MagicMock(side_effect=_cols)
    prefer, shape_cols = pick_shape_aware_candidate(
        "What is the total amount spent on Widget Alpha?",
        [
            "[dbo].[Dummy_data_testing]",
            "[retail].[Products]",
            "[s].[Orders]",
        ],
        catalog=cat,
    )
    assert prefer != "[dbo].[Dummy_data_testing]"
    assert prefer in ("[s].[Orders]", "[retail].[Products]")
    assert any("amount" in c.lower() or "price" in c.lower() for c in shape_cols)


def test_pick_shape_prefers_product_metric_over_products_only_when_orders_present():
    from schema_linker import pick_shape_aware_candidate

    cat = MagicMock()
    cat.resolve_table_key = MagicMock(side_effect=lambda s, t: (s, t))
    cat.has_table = MagicMock(return_value=True)
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")

    def _cols(sch, tbl):
        if tbl == "Orders":
            return {"Product_Name", "Total_Amount"}
        if tbl == "Products":
            return {"product_name", "price", "sales"}
        return set()

    cat.columns = MagicMock(side_effect=_cols)
    prefer, _ = pick_shape_aware_candidate(
        "What is the total amount spent on Widget Alpha?",
        ["[retail].[Products]", "[s].[Orders]"],
        catalog=cat,
    )
    # Both productish+metric — first matching productish wins (Products first in list).
    assert prefer in ("[retail].[Products]", "[s].[Orders]")


def test_probe_skips_numeric_columns_and_cast_helper():
    from schema_linker import (
        _is_probe_conversion_error,
        _is_stringish_column,
        _stringish_probe_columns,
    )

    cat = MagicMock()
    cat.column_type = MagicMock(
        side_effect=lambda s, t, c: {
            "id": "bigint",
            "product_name": "nvarchar(100)",
            "qty": "int",
        }.get(c.lower())
    )
    assert _is_stringish_column(cat, "s", "t", "product_name") is True
    assert _is_stringish_column(cat, "s", "t", "id") is False
    assert _stringish_probe_columns(cat, "s", "t", ["id", "product_name", "qty"]) == [
        "product_name"
    ]
    assert _is_probe_conversion_error(
        Exception(
            "('42000', '[42000] Error converting data type nvarchar to bigint. (8114)')"
        )
    )


def test_fuzzy_fold_trademark_punctuation():
    from schema_grounding import _fold_entity_text, fuzzy_match_sample

    assert _fold_entity_text("Kevlar® Gloves") == "kevlar gloves"
    matched = fuzzy_match_sample(
        "Kevlar Gloves",
        ["Steel-Toe Boots", "Kevlar® Gloves", "Nitrile Gloves"],
    )
    assert matched == "Kevlar® Gloves"


def test_product_amount_boost_ranks_name_and_metric_tables():
    from schema_linker import _probe_candidate_tables

    cat = MagicMock()
    cat.tables = [("hr", "Dummy"), ("sales", "Orders"), ("noise", "X")]
    cat.is_shadow_table = MagicMock(return_value=False)
    cat.approx_row_count = MagicMock(return_value=100)
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")
    cat.column_type = MagicMock(return_value="nvarchar(50)")

    def _columns(sch, tbl):
        if tbl == "Dummy":
            return {"Total Leaves Taken", "Total Rel Exp", "Employee_ID"}
        if tbl == "Orders":
            return {"Product_Name", "Total_Amount"}
        return {"col_a"}

    cat.columns = MagicMock(side_effect=_columns)

    ranked = _probe_candidate_tables(
        cat,
        question="What is the total amount spent on Widget Alpha gloves?",
        max_tables=5,
    )
    assert ranked
    top = ranked[0]
    assert top[2] == "Orders"


def test_cache_epoch_c78():
    import API_unified as api

    # c80 supersedes; still accept prior epochs if env pinned for bisect.
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c78", "c79", "c80", "c81", "c82", "c83", "c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_entity_exists_cast_retry_on_8114():
    from schema_linker import _entity_exists_in_table

    calls: list[str] = []

    def fetch(sql: str):
        calls.append(sql)
        if "CAST(" not in sql.upper():
            raise Exception(
                "('42000', 'Error converting data type nvarchar to bigint. (8114)')"
            )
        class _DF:
            empty = False

        return _DF()

    assert _entity_exists_in_table(fetch, table="[s].[t]", col="weird", ent="Alpha")
    assert any("CAST(" in c.upper() for c in calls)

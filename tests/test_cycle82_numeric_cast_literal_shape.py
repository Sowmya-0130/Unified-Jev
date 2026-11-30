"""Cycle 82: TRY_CAST numeric repair + plural literal + document/fine shape gate."""
from __future__ import annotations

from types import SimpleNamespace

import API_unified as api
from question_clarify import soft_plural_literal_corrections
from schema_linker import (
    pick_shape_aware_candidate,
    question_wants_document_fine,
)
from sql_deterministic_repair import try_patch_numeric_try_cast
from sql_tool_outcome import is_numeric_cast_error_body


def test_cache_epoch_c82():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c82", "c83", "c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_numeric_cast_error_detects_8117_8114():
    body8117 = (
        "An error occurred while executing the query: ('42000', "
        "'[42000] Operand data type nvarchar is invalid for avg operator. (8117)')"
    )
    body8114 = (
        "An error occurred while executing the query: ('42000', "
        "'[42000] Error converting data type nvarchar to float. (8114)')"
    )
    assert is_numeric_cast_error_body(body8117)
    assert is_numeric_cast_error_body(body8114)
    assert not is_numeric_cast_error_body('[{"a":1}]')


def test_try_patch_avg_nvarchar_to_try_cast():
    sql = (
        "SELECT TOP (100) [category], AVG([expenseratio_pct]) AS [average_expenseratio_pct] "
        "FROM [dbo].[AON_mf_sql_data] GROUP BY [category]"
    )
    patched = try_patch_numeric_try_cast(sql)
    assert patched is not None
    assert "TRY_CAST" in patched.upper()
    assert "expenseratio_pct" in patched
    assert "AVG(" in patched.upper()


def test_try_patch_rewrites_hard_cast_float():
    import re

    sql = (
        "SELECT AVG(CAST([dbo].[T].[expenseratio_pct] AS FLOAT)) AS avg_x "
        "FROM [dbo].[T]"
    )
    patched = try_patch_numeric_try_cast(sql)
    assert patched is not None
    assert re.search(r"(?i)AVG\s*\(\s*TRY_CAST", patched)
    # Outer aggregate must not be AVG(CAST(... AS FLOAT)).
    assert not re.search(r"(?i)AVG\s*\(\s*CAST\s*\(", patched)


def test_soft_plural_notices_to_notice():
    sql = (
        "SELECT SUM([fine_amount]) FROM [dbo].[AMH_Data] "
        "WHERE [document_type] = N'Late Rent Payment Notices'"
    )
    samples = {
        "[dbo].[AMH_Data]": {
            "document_type": ["Late Rent Payment Notice", "Eviction Notice"]
        }
    }
    corr = soft_plural_literal_corrections(sql, samples_map=samples)
    assert corr
    assert any(
        a.lower().endswith("notices") and b.lower().endswith("notice") for a, b in corr
    )


def test_soft_plural_skips_without_samples():
    sql = (
        "SELECT SUM([x]) FROM [dbo].[T] WHERE [name] = N'Kevlar Gloves'"
    )
    # Cycle 83: blind plural without Samples must not rewrite.
    assert soft_plural_literal_corrections(sql) == []
    assert soft_plural_literal_corrections(sql, samples_map={}) == []


def test_soft_plural_skips_single_token():
    sql = "SELECT * FROM [dbo].[T] WHERE [name] = N'Mars'"
    samples = {"[dbo].[T]": {"name": ["Mars", "Venus"]}}
    assert soft_plural_literal_corrections(sql, samples_map=samples) == []


def test_question_wants_document_fine():
    assert question_wants_document_fine(
        "What is the total fine amount for Late Rent Payment Notices?"
    )
    assert not question_wants_document_fine(
        "Which departments have the largest budgets?"
    )


def _stub_catalog():
    cols = {
        ("retail", "Products"): ["product_name", "price", "sales"],
        ("dbo", "AMH_Data"): ["document_type", "fine_amount"],
    }
    return SimpleNamespace(
        resolve_table_key=lambda sch, tbl: (sch, tbl),
        has_table=lambda sch, tbl: (sch, tbl) in cols,
        columns=lambda sch, tbl: list(cols.get((sch, tbl), [])),
        bracketed=lambda sch, tbl: f"[{sch}].[{tbl}]",
    )


def test_pick_shape_skips_products_for_fine_question():
    stub = _stub_catalog()
    q = "What is the total fine amount for Late Rent Payment Notices?"
    prefer, _cols = pick_shape_aware_candidate(
        q,
        ["[retail].[Products]", "[dbo].[AMH_Data]"],
        catalog=stub,  # type: ignore[arg-type]
    )
    assert prefer == "[dbo].[AMH_Data]"
    prefer2, cols2 = pick_shape_aware_candidate(
        q, ["[retail].[Products]"], catalog=stub  # type: ignore[arg-type]
    )
    assert prefer2 == ""
    assert cols2 == []

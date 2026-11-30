"""Cycle 86: sample-hit rebind must rewrite fully-qualified columns (ODBC 4104)."""
from __future__ import annotations

from types import SimpleNamespace

import API_unified as api
from schema_linker import (
    rewrite_sql_bracketed_table,
    try_rebind_sql_to_sample_hit,
)


def test_cache_epoch_c86():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c86", "c87", "c88", "c89", "c90")


def test_rewrite_sql_bracketed_table_all_quals():
    sql = (
        "SELECT SUM([Intellitag_data].[Orders].[Total_Amount]) AS Total "
        "FROM [Intellitag_data].[Orders] "
        "WHERE LOWER([Intellitag_data].[Orders].[Product_Name]) = LOWER(N'Kevlar Gloves')"
    )
    out = rewrite_sql_bracketed_table(
        sql, "[Intellitag_data].[Orders]", "[Unified_email].[orders]"
    )
    assert "[Unified_email].[orders]" in out
    assert "Intellitag_data" not in out
    assert "Product_Name" in out
    assert "Total_Amount" in out


def test_try_rebind_rewrites_qualified_columns_not_just_from():
    """Live b0e3b507ff19: FROM swapped, Intellitag quals left → 4104. Must not recur."""
    cols = {
        ("Intellitag_data", "Orders"): ["Product_Name", "Total_Amount"],
        ("Unified_email", "orders"): ["Product_Name", "Total_Amount"],
    }
    stub = SimpleNamespace(
        resolve_table_key=lambda sch, tbl: (sch, tbl),
        has_table=lambda sch, tbl: (sch, tbl) in cols,
        columns=lambda sch, tbl: list(cols.get((sch, tbl), [])),
        bracketed=lambda sch, tbl: f"[{sch}].[{tbl}]",
    )
    sql = (
        "SELECT SUM([Intellitag_data].[Orders].[Total_Amount]) AS Total_Amount_Spent "
        "FROM [Intellitag_data].[Orders] "
        "WHERE LOWER([Intellitag_data].[Orders].[Product_Name]) = LOWER(N'Kevlar Gloves')"
    )
    samples = {
        "[Intellitag_data].[Orders]": {"Product_Name": ["Boot X", "Other"]},
        "[Unified_email].[orders]": {"Product_Name": ["Kevlar® Gloves", "Boot Y"]},
    }
    out = try_rebind_sql_to_sample_hit(
        sql,
        entities=["Kevlar Gloves"],
        samples_map=samples,
        candidates=["[Unified_email].[orders]", "[Intellitag_data].[Orders]"],
        catalog=stub,  # type: ignore[arg-type]
        failed_table="[Intellitag_data].[Orders]",
    )
    assert out is not None
    new_sql, corr = out
    assert "[Unified_email].[orders]" in new_sql
    assert "Intellitag_data" not in new_sql
    assert "Kevlar®" in new_sql or any("®" in b for _, b in corr)
    # No half-swap: every qual must be the target table.
    assert new_sql.lower().count("unified_email") >= 2


def test_orchestrator_pre_architect_sample_pin_present():
    from pathlib import Path

    text = Path("orchestrator.py").read_text(encoding="utf-8")
    assert "Pre-Architect sample-hit pin" in text
    assert "rewrite_sql_bracketed_table" in Path("schema_linker.py").read_text(
        encoding="utf-8"
    )

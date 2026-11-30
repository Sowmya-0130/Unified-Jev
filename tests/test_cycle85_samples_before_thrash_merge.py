"""Cycle 85: Samples/TM before alt-table; no ID=name; Combined soft DB note."""
from __future__ import annotations

from pathlib import Path

import API_unified as api
from both_answer import merge_both_responses, _extract_sql_metric, _sql_answer_is_failure
from question_clarify import corrections_from_sql_literals
from response_ui import DB_SECTION_HEADER, DOC_SECTION_HEADER, format_combined_answer_markdown
from schema_linker import (
    is_identifier_code_column,
    prefer_sample_hit_candidate,
    sql_binds_multiword_entity_to_id_column,
)


def test_cache_epoch_c85():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c85", "c86", "c87", "c88", "c89", "c90")


def test_orchestrator_literal_before_table_repair():
    text = Path("orchestrator.py").read_text(encoding="utf-8")
    lit = text.index("Empty-result literal repair")
    tbl = text.index("Empty-result table repair")
    assert lit < tbl
    assert "ALWAYS refresh selected-table vocab" in text or "Cycle 85: ALWAYS refresh" in text
    assert "sample-hit rebind" in text or "try_rebind_sql_to_sample_hit" in text
    assert "prefetch_candidate_samples" in text


def test_tm_fuzzy_literal_corrections_gloves_registered():
    sql = (
        "SELECT SUM([Total_Amount]) FROM [dbo].[Orders] "
        "WHERE [Product_Name] = N'Kevlar Gloves'"
    )
    samples = {
        "[dbo].[Orders]": {"Product_Name": ["Kevlar Gloves®", "Chemical Resistant Boots"]}
    }
    corr = corrections_from_sql_literals(sql, samples)
    assert corr
    assert any("gloves" in a.lower() and "®" in b for a, b in corr)


def test_id_column_detection_and_sql_bind():
    assert is_identifier_code_column("Product_ID")
    assert is_identifier_code_column("sku")
    assert not is_identifier_code_column("Product_Name")
    assert not is_identifier_code_column("item_name")
    bad = (
        "SELECT SUM([Total_Amount]) FROM [FMCG_data].[orders_info] "
        "WHERE LOWER([Product_ID]) = LOWER(N'Kevlar Gloves')"
    )
    assert sql_binds_multiword_entity_to_id_column(bad, "Kevlar Gloves")
    good = (
        "SELECT SUM([Total_Amount]) FROM [dbo].[Orders] "
        "WHERE LOWER([Product_Name]) = LOWER(N'Kevlar Gloves')"
    )
    assert not sql_binds_multiword_entity_to_id_column(good, "Kevlar Gloves")


def test_prefer_sample_hit_over_shape_only_clone():
    from types import SimpleNamespace

    cols = {
        ("a", "Orders"): ["Product_Name", "Total_Amount", "Order_Id"],
        ("b", "orders"): ["Product_Name", "Total_Amount", "Order_Id"],
    }
    stub = SimpleNamespace(
        resolve_table_key=lambda sch, tbl: (sch, tbl),
        has_table=lambda sch, tbl: (sch, tbl) in cols,
        columns=lambda sch, tbl: list(cols.get((sch, tbl), [])),
        bracketed=lambda sch, tbl: f"[{sch}].[{tbl}]",
    )
    samples = {
        "[b].[orders]": {"Product_Name": ["Kevlar Gloves®"]},
        "[a].[Orders]": {"Product_Name": ["Other Thing"]},
    }
    q = "What is the total amount spent on Kevlar Gloves?"
    prefer, _ = prefer_sample_hit_candidate(
        q,
        ["[a].[Orders]", "[b].[orders]"],
        entities=["Kevlar Gloves"],
        samples_map=samples,
        catalog=stub,  # type: ignore[arg-type]
    )
    assert prefer == "[b].[orders]"


def test_try_rebind_sql_to_sample_hit_table_and_tm():
    from types import SimpleNamespace

    from schema_linker import try_rebind_sql_to_sample_hit

    cols = {
        ("intellitag", "Orders"): ["Product_Name", "Total_Amount"],
        ("dupoint", "Orders"): ["Product_Name", "Total_Amount"],
    }
    stub = SimpleNamespace(
        resolve_table_key=lambda sch, tbl: (sch, tbl),
        has_table=lambda sch, tbl: (sch, tbl) in cols,
        columns=lambda sch, tbl: list(cols.get((sch, tbl), [])),
        bracketed=lambda sch, tbl: f"[{sch}].[{tbl}]",
    )
    sql = (
        "SELECT SUM([intellitag].[Orders].[Total_Amount]) FROM [intellitag].[Orders] "
        "WHERE [intellitag].[Orders].[Product_Name] = N'Kevlar Gloves'"
    )
    samples = {
        "[intellitag].[Orders]": {"Product_Name": ["Boot X"]},
        "[dupoint].[Orders]": {"Product_Name": ["Kevlar Gloves®"]},
    }
    out = try_rebind_sql_to_sample_hit(
        sql,
        entities=["Kevlar Gloves"],
        samples_map=samples,
        candidates=["[dupoint].[Orders]", "[intellitag].[Orders]"],
        catalog=stub,  # type: ignore[arg-type]
        failed_table="[intellitag].[Orders]",
    )
    assert out is not None
    new_sql, corr = out
    assert "[dupoint].[Orders]" in new_sql
    assert "intellitag" not in new_sql.lower()
    assert "Gloves®" in new_sql or any("®" in b for _, b in corr)


def test_merge_soft_db_note_with_docs(monkeypatch):
    monkeypatch.setattr(api, "MERGE_NODE_ENABLED", False)
    sql_resp = {
        "query_answer": (
            "I looked that up, but I couldn't find any matching rows for that."
        ),
        "final_answer": {
            "query_answer": (
                "I looked that up, but I couldn't find any matching rows for that."
            )
        },
        "searched_tables": ["[Intellitag_data].[Orders]", "[Unified_email].[orders]"],
    }
    sem_resp = {
        "llm_answer": "Returns are accepted within 30 days of purchase.",
        "final_answer": {"llm_answer": "Returns are accepted within 30 days of purchase."},
    }
    assert _sql_answer_is_failure(sql_resp["query_answer"])
    assert _extract_sql_metric(sql_resp) == ""
    merged = merge_both_responses("spent and documentation about returns?", sql_resp, sem_resp)
    assert "matching numbers" in (merged.get("query_answer") or "").lower()
    assert "Orders" in (merged.get("query_answer") or "")
    md = format_combined_answer_markdown(
        query_answer=merged.get("query_answer") or "",
        llm_answer=merged.get("llm_answer") or "",
    )
    assert DB_SECTION_HEADER in md
    assert DOC_SECTION_HEADER in md
    assert "30 days" in md.lower()

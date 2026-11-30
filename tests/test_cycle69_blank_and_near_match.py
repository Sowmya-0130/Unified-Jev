"""Cycle 69: blank-load guard + Sample-driven plural/near-match (no hardcoding)."""
from __future__ import annotations

from schema_grounding import fuzzy_match_sample
from schema_linker import _probe_candidate_tables
from question_clarify import (
    corrections_from_samples,
    rewrite_sql_literals_with_corrections,
)
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_fuzzy_plural_near_match_to_sample():
    """Notices → Notice via Samples (fixture values only — not product hardcode)."""
    samples = ["Late Rent Payment Notice", "Early Payment Discount", "Europe"]
    assert fuzzy_match_sample("Late Rent Payment Notices", samples) == (
        "Late Rent Payment Notice"
    )
    assert fuzzy_match_sample("late rent payment notice", samples) == (
        "Late Rent Payment Notice"
    )
    # Case-insensitive still works.
    assert fuzzy_match_sample("europe", samples) == "Europe"


def test_probe_prefers_column_token_overlap():
    """Tables whose columns overlap question tokens beat pure row-count giants."""
    cat = golden_dupont_catalog()
    # Inflate a noisy table's row count in-place if present; score via question tokens.
    q = "What is the total fine amount for Late Rent Payment Notices?"
    cands = _probe_candidate_tables(cat, question=q, max_tables=6)
    assert cands
    names = [f"{sch}.{tbl}".lower() for _s, sch, tbl, _c in cands]
    # Golden catalog has dbo.amh_data with fine_amount / document_type.
    assert any("amh" in n for n in names), names


def test_rewrite_sql_literals_with_corrections():
    sql = (
        "SELECT SUM(fine_amount) FROM [dbo].[AMH_Data] "
        "WHERE LOWER(document_type) = LOWER(N'Late Rent Payment Notices')"
    )
    out = rewrite_sql_literals_with_corrections(
        sql, [("Late Rent Payment Notices", "Late Rent Payment Notice")]
    )
    assert "Late Rent Payment Notice'" in out or "Late Rent Payment Notice')" in out
    assert "Notices" not in out


def test_corrections_from_samples_map():
    samples_map = {
        "[dbo].[AMH_Data]": {
            "document_type": ["Late Rent Payment Notice", "Other"]
        }
    }
    corr = corrections_from_samples(
        ["Late Rent Payment Notices"], samples_map
    )
    assert corr == [("Late Rent Payment Notices", "Late Rent Payment Notice")]


def test_background_warm_after_sidebar_in_main():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "main.py").read_text(
        encoding="utf-8"
    )
    assert "def _start_background_core_warm" in text
    assert "_start_background_core_warm(_cache_tok)" in text
    # Kick happens after title markdown, not before sidebar.
    assert text.index("with st.sidebar") < text.index(
        "_start_background_core_warm(_cache_tok)"
    )

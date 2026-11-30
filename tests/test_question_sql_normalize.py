from __future__ import annotations

from question_sql_normalize import normalize_question_for_sql
from question_time import parse_time_window
from sql_catalog import SqlCatalog


def _sample_cat() -> SqlCatalog:
    return SqlCatalog(
        tables={
            ("dupoint_email_data", "orders"): {
                "Total_Amount",
                "Product_Name",
                "Order_Date",
            },
            ("gcc_hackathon", "clients"): {"Region", "Client_Name"},
        },
        display_names={
            ("dupoint_email_data", "orders"): ("dupoint_email_data", "Orders"),
            ("gcc_hackathon", "clients"): ("GCC_Hackathon", "clients"),
        },
    )


def test_catalog_typo_expands_schema_and_measure():
    """Dupont≈dupoint comes from catalog fuzzy match — not a hardcoded synonym."""
    cat = _sample_cat()
    q = "What were the total Dupont order amounts for Kevlar Gloves in 2025?"
    n = normalize_question_for_sql(q, catalog=cat)
    assert "dupoint" in n.lower()
    assert "dupont" not in n.lower()
    assert "dupoint_email_data" in n.lower()
    assert "Orders" in n or "orders" in n.lower()
    assert "Total_Amount" in n


def test_gcc_token_appends_matching_catalog_table():
    cat = _sample_cat()
    n = normalize_question_for_sql(
        "How many clients are in the Europe region in GCC?",
        catalog=cat,
    )
    assert "GCC_Hackathon" in n or "gcc_hackathon" in n.lower()


def test_no_catalog_returns_original():
    q = "What is the total for widgets?"
    assert normalize_question_for_sql(q, catalog=SqlCatalog(tables={})) == q


def test_parse_calendar_year_2025_in_phrase():
    q = "total Dupont order amounts for Kevlar Gloves in 2025"
    tw = parse_time_window(q)
    assert tw is not None
    assert tw.kind == "calendar_year"
    assert "2025" in tw.raw_phrase

"""Regression: question-aware column mapping (never drop Product_Name for Date)."""
from __future__ import annotations

import json

from answer_template import (
    format_dynamic_answer,
    missing_requested_column_values,
    select_output_columns,
)
from intent_judge import audit_answer_covers_db_rows


ORDERS_Q = (
    "Show all orders in chronological order, with the product name and amount for each."
)


def test_select_columns_from_question_not_first_string():
    cols = ["Order_Date", "Product_Name", "Total_Amount"]
    selected = select_output_columns(ORDERS_Q, cols)
    assert "Product_Name" in selected
    assert "Total_Amount" in selected
    assert "Order_Date" in selected


def test_order_id_not_shown_when_not_asked():
    """'show all orders' must not unlock Order_Id — only asked fields."""
    cols = ["Order_Id", "Order_Date", "Product_Name", "Total_Amount"]
    selected = select_output_columns(ORDERS_Q, cols)
    assert "Order_Id" not in selected
    assert "Product_Name" in selected
    assert "Total_Amount" in selected
    rows = [
        {
            "Order_Id": "O1082",
            "Order_Date": "2025-01-01",
            "Product_Name": "Steel-Toe Boots",
            "Total_Amount": 260.7,
        }
    ]
    ans = format_dynamic_answer(ORDERS_Q, rows)
    assert "Steel-Toe Boots" in ans
    assert "260.7" in ans
    assert "O1082" not in ans
    assert "Order Id" not in ans


def test_format_keeps_product_name_with_date_and_amount():
    rows = [
        {
            "Order_Date": "2025-01-01",
            "Product_Name": "Kevlar Gloves",
            "Total_Amount": 260.7,
        }
    ]
    ans = format_dynamic_answer(ORDERS_Q, rows)
    assert "Kevlar Gloves" in ans
    assert "260.7" in ans
    # Chat-style friendly date (not label dump).
    assert "Jan 1, 2025" in ans
    assert "Here's what I found" in ans
    assert "Product Name:" not in ans
    assert "Order Id" not in ans
    # Must not collapse to date-only hero label.
    assert not ans.strip().startswith("- **2025")


def test_category_units_still_compact_list():
    rows = [
        {"Category": "Electronics", "Units_Sold": 50},
        {"Category": "Clothing", "Units_Sold": 30},
    ]
    ans = format_dynamic_answer("How many units sold in each category?", rows)
    assert "1. **Electronics**: 50" in ans
    assert "2. **Clothing**: 30" in ans
    assert "Here are **2**" in ans


def test_chat_style_orders_list_no_labels():
    rows = [
        {
            "Order_Id": "O1082",
            "Order_Date": "2025-01-01",
            "Product_Name": "Steel-Toe Boots",
            "Total_Amount": 260.7,
        },
        {
            "Order_Id": "O1167",
            "Order_Date": "2025-01-01",
            "Product_Name": "Kevlar Gloves",
            "Total_Amount": 136.74,
        },
    ]
    ans = format_dynamic_answer(ORDERS_Q, rows)
    assert "1. **Steel-Toe Boots** — **260.7**" in ans
    assert "2. **Kevlar Gloves** — **136.74**" in ans
    assert "O1082" not in ans
    assert "Order Id" not in ans
    assert "Product Name:" not in ans


def test_s13_rejects_dropped_product_name():
    rows = [
        {
            "Order_Date": "2025-01-01",
            "Product_Name": "Kevlar Gloves",
            "Total_Amount": 260.7,
        }
    ]
    payload = json.dumps(rows)
    bad = "Date: **2025-01-01**, Amount: **260.7**"
    assert "Product_Name" in missing_requested_column_values(ORDERS_Q, bad, rows)
    verdict = audit_answer_covers_db_rows(
        question=ORDERS_Q,
        answer=bad,
        result_payload=payload,
    )
    assert verdict["is_valid"] is False
    assert "Product_Name" in (verdict.get("missing_columns") or [])


def test_s13_accepts_full_product_date_amount():
    rows = [
        {
            "Order_Date": "2025-01-01",
            "Product_Name": "Kevlar Gloves",
            "Total_Amount": 260.7,
        }
    ]
    payload = json.dumps(rows)
    good = format_dynamic_answer(ORDERS_Q, rows)
    verdict = audit_answer_covers_db_rows(
        question=ORDERS_Q,
        answer=good,
        result_payload=payload,
    )
    assert verdict["is_valid"] is True

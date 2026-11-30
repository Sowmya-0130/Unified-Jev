"""Format Auditor: answer must match asked fields only (dynamic, no hardcodes)."""
from __future__ import annotations

import json

from answer_template import format_dynamic_answer, select_output_columns
from format_auditor import audit_answer_format, extra_unasked_column_values
from intent_judge import audit_answer_covers_db_rows

Q = (
    "Show all orders in chronological order, with the product name and amount for each."
)


def test_select_omits_unasked_id():
    cols = ["Order_Id", "Order_Date", "Product_Name", "Total_Amount"]
    selected = select_output_columns(Q, cols)
    assert "Order_Id" not in selected
    assert "Product_Name" in selected
    assert "Total_Amount" in selected
    assert "Order_Date" in selected


def test_format_auditor_rejects_extra_order_id():
    rows = [
        {
            "Order_Id": "O1082",
            "Order_Date": "2025-01-01",
            "Product_Name": "Steel-Toe Boots",
            "Total_Amount": 260.7,
        }
    ]
    bad = (
        "Order Id: **O1082**, Product Name: **Steel-Toe Boots**, "
        "Total Amount: **260.7** (Order Date: 2025-01-01)"
    )
    assert "Order_Id" in extra_unasked_column_values(Q, bad, rows)
    verdict = audit_answer_format(
        question=Q, answer=bad, result_payload=json.dumps(rows)
    )
    assert verdict["is_valid"] is False
    assert "Order_Id" in (verdict.get("extra_fields") or [])


def test_format_auditor_accepts_asked_only():
    rows = [
        {
            "Order_Id": "O1082",
            "Order_Date": "2025-01-01",
            "Product_Name": "Steel-Toe Boots",
            "Total_Amount": 260.7,
        }
    ]
    good = format_dynamic_answer(Q, rows)
    assert "O1082" not in good
    verdict = audit_answer_format(
        question=Q, answer=good, result_payload=json.dumps(rows)
    )
    assert verdict["is_valid"] is True
    # S13 wrapper also passes
    assert audit_answer_covers_db_rows(
        question=Q, answer=good, result_payload=json.dumps(rows)
    )["is_valid"] is True


def test_category_breakdown_still_ok():
    rows = [
        {"Category": "Electronics", "Units_Sold": 50},
        {"Category": "Clothing", "Units_Sold": 30},
    ]
    q = "How many units sold in each category?"
    ans = format_dynamic_answer(q, rows)
    v = audit_answer_format(question=q, answer=ans, result_payload=json.dumps(rows))
    assert v["is_valid"] is True

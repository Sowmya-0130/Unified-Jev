from __future__ import annotations

from answer_template import build_insight_from_sql_result, format_prose_from_row


def test_text_and_numeric_dynamic_merge():
    row = {"Dept": "HR", "Avg_Leave": 5}
    prose = format_prose_from_row("", row)
    assert "**HR**" in prose
    assert "5" in prose


def test_topn_payload_includes_name_and_amount():
    payload = '[{"Product_Name": "Kevlar Gloves", "Total_Amount": 24320.0}]'
    out = build_insight_from_sql_result(
        payload,
        "SELECT TOP 5 Product_Name, SUM(Total_Amount) AS Total_Amount FROM t GROUP BY Product_Name",
    )
    assert out
    assert "Kevlar Gloves" in out["query_answer"]
    assert "24,320" in out["query_answer"] or "24320" in out["query_answer"]
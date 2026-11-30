from __future__ import annotations

from answer_template import insight_missing_row_text, should_prefer_template_insight
from response_ui import answer_section_header, response_type_for_analysis


def test_response_type_mapping():
    assert response_type_for_analysis("SQL-based") == "database"
    assert response_type_for_analysis("Semantic-based") == "documents"
    assert response_type_for_analysis("Both-independent") == "combined"


def test_dynamic_headers():
    assert "Database Answer" in answer_section_header("database")
    assert "Document Insights" in answer_section_header("documents")
    assert "Combined Answer" in answer_section_header("combined")


def test_template_preferred_for_text_rows():
    payload = '[{"Product_Name": "Kevlar", "Total_Amount": 1}]'
    assert should_prefer_template_insight(payload)


def test_insight_missing_text_detected():
    payload = '[{"Product_Name": "Kevlar", "Total_Amount": 1}]'
    assert insight_missing_row_text("The total order amount is 1", payload)
from __future__ import annotations

from pipeline_response import build_response


def test_build_response_prefers_latest_sql_and_sets_generated_sql():
    transcript = [
        {
            "name": "Sql_Generator",
            "content": '{"sql_query": "SELECT 1 FROM [di].[expenses]", "sql_question": "draft"}',
        },
        {
            "name": "Sql_Generator",
            "content": (
                '{"sql_query": "SELECT SUM(Total_Amount) FROM [dupoint_email_data].[Orders] '
                "WHERE Product_Name = 'Kevlar Gloves'\", \"sql_question\": \"fixed\"}"
            ),
        },
    ]
    resp = build_response({}, transcript, analysis_type="SQL-based")
    assert "dupoint_email_data" in (resp.get("query") or "")
    assert "Kevlar Gloves" in (resp.get("query") or "")
    assert resp.get("generated_sql") == resp.get("query")

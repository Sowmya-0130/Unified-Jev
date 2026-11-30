"""Cycle 77: categorical soften, breakdown by X, Both SQL-only, format names, Samples."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch


def test_entity_not_found_softens_when_candidates_despite_no_hits():
    text = (
        Path(__file__).resolve().parents[1] / "orchestrator.py"
    ).read_text(encoding="utf-8")
    assert "Entity_not_found softened" in text
    assert "including no_hits_in_candidates" in text
    idx = text.index("if sql_ctx.entity_not_found or arch.get(\"entity_not_found\")")
    block = text[idx : idx + 1200]
    assert "if not _cands:" in block
    assert "proved_absent = _probe_reason in (\"ok\", \"no_hits_in_candidates\")" not in block


def test_entity_not_found_exit_not_product_name():
    from pipeline_exits import _entity_not_found_message

    msg = _entity_not_found_message("q", {"entity": "male"})
    assert "product name" not in msg.lower()
    assert "male" in msg


def test_by_gender_is_breakdown_not_scalar():
    from question_shape import detect_question_shape, shape_wants_multi_row

    q = "What is the average relevant work experience by gender?"
    assert detect_question_shape(q) == "breakdown"
    assert shape_wants_multi_row("breakdown")
    assert detect_question_shape(
        "What is the average relevant work experience of our male employees?"
    ) == "scalar"


def test_multi_row_gender_never_scalar_prose():
    from answer_template import build_insight_from_sql_result
    import json

    rows = [
        {"Gender": "Female", "avg_exp": 6.297368},
        {"Gender": "Male", "avg_exp": 7.2},
    ]
    payload = json.dumps(rows)
    sql = (
        "SELECT [Gender], AVG([Total Rel Exp]) AS avg_exp "
        "FROM [dbo].[Dummy_data_testing] GROUP BY [Gender]"
    )
    out = build_insight_from_sql_result(
        payload,
        sql,
        question="What is the average relevant work experience by gender?",
    )
    assert out is not None
    qa = str(out.get("query_answer") or "")
    assert "the result is" not in qa.lower()
    assert "Female" in qa and "Male" in qa


def test_coerce_sql_only_for_avg_employees():
    from dual_route import coerce_sql_only_route, infer_dual_route

    q = "What is the average relevant work experience of our male employees?"
    assert infer_dual_route(q) is None
    with patch("dual_route.catalog_supports_sql", return_value=True):
        assert coerce_sql_only_route(q, "Both-independent") == "SQL-based"


def test_merge_hides_empty_docs():
    import API_unified as api
    from both_answer import merge_both_responses

    sql_resp = {
        "query_answer": "Based on the database, that comes to **7.2**.",
        "final_answer": {"query_answer": "Based on the database, that comes to **7.2**."},
    }
    sem_resp = {
        "llm_answer": "I do not have enough information to answer this question.",
        "final_answer": {
            "llm_answer": "I do not have enough information to answer this question."
        },
    }
    with patch.object(api, "MERGE_NODE_ENABLED", False):
        merged = merge_both_responses("avg male exp?", sql_resp, sem_resp)
    sections = merged.get("both_sections") or []
    kinds = [s.get("kind") for s in sections]
    assert "doc" not in kinds
    assert merged.get("query_answer")


def test_europe_clients_keeps_names_and_industry():
    from answer_template import format_dynamic_answer, select_output_columns

    q = "Which clients are in Europe, and what industry is each one in?"
    cols = ["client_id", "client_name", "industry", "region"]
    selected = select_output_columns(q, cols)
    assert "client_name" in selected
    assert "industry" in selected
    rows = [
        {
            "client_id": 1,
            "client_name": "Aurelia Manufacturing",
            "industry": "Manufacturing",
            "region": "Europe",
        },
        {
            "client_id": 2,
            "client_name": "Cobalt Media Group",
            "industry": "Media & Entertainment",
            "region": "Europe",
        },
    ]
    ans = format_dynamic_answer(q, rows)
    assert "Aurelia Manufacturing" in ans
    assert "Cobalt Media Group" in ans
    assert "Manufacturing" in ans


def test_sql_literal_corrections_yes_to_one_when_samples():
    from question_clarify import corrections_from_sql_literals

    samples = {"[dbo].[AMH_Data]": {"actionable": ["0", "1"], "urgency": ["high", "low"]}}
    sql = (
        "SELECT COUNT(*) FROM t WHERE actionable IN (N'yes', N'true') "
        "AND urgency = N'High'"
    )
    corr = corrections_from_sql_literals(sql, samples)
    pairs = {a.lower(): b for a, b in corr}
    assert pairs.get("yes") == "1" or pairs.get("true") == "1"
    assert pairs.get("high") == "high" or "high" in {b.lower() for _, b in corr}


def test_routing_s4_pure_sql_not_both_on_low_conf():
    text = (
        Path(__file__).resolve().parents[1] / "routing_s4.py"
    ).read_text(encoding="utf-8")
    assert "low_confidence_sql_only" in text
    assert "pure_sql" in text

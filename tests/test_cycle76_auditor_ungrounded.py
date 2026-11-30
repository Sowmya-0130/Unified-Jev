"""Cycle 76: Data Auditor force on ungrounded, format enforce, phone, cache epoch."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import API_unified as api


def test_pipeline_cache_epoch_default():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c76", "c77", "c78", "c79", "c80", "c81", "c82", "c83", "c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_cache_version_includes_epoch():
    from jev_s3_cache_version import current_s3_cache_version

    ver = current_s3_cache_version()
    assert api.PIPELINE_CACHE_EPOCH in ver


def test_ungrounded_ents_force_intent_llm_not_heuristic_pass():
    from intent_judge import judge_sql_intent

    q = "What is the total order amount for Widget Alpha and Widget Beta?"
    sql = (
        "SELECT SUM([Total_Amount]) AS [Total] "
        "FROM [noise].[orders] "
        "WHERE [Product_Name] IN (N'Widget Alpha', N'Widget Beta')"
    )
    with patch("intent_judge._run_intent_llm") as llm:
        llm.return_value = (
            '{"is_intent_match": false, "explanation": "wrong table", '
            '"fix_instruction": "use a table that holds these products"}'
        )
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=True,
            extracted_entities=["Widget Alpha", "Widget Beta"],
            entity_hit_tables=[],
            entity_table_candidates=["[sales].[orders]", "[sales].[items]"],
        )
        llm.assert_called()
    assert v.get("source") != "heuristic_pass"
    assert v.get("is_intent_match") is False


def test_correct_sql_outside_shortlist_accepted_by_llm():
    """Cycle 75 keep: outside shortlist is OK when Intent LLM accepts."""
    from intent_judge import judge_sql_intent

    q = "What is the total order amount for Widget Alpha?"
    sql = (
        "SELECT SUM([Total_Amount]) AS [Total] "
        "FROM [dupoint_email_data].[Orders] "
        "WHERE LOWER([Product_Name]) = LOWER(N'Widget Alpha')"
    )
    with patch("intent_judge._run_intent_llm") as llm:
        llm.return_value = '{"is_intent_match": true, "explanation": "ok"}'
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=True,
            extracted_entities=["Widget Alpha"],
            entity_hit_tables=[],
            entity_table_candidates=["[sales].[orders]"],
        )
        llm.assert_called()
    assert v.get("is_intent_match") is True
    assert v.get("source") != "heuristic_candidate_allowlist"


def test_grounded_hit_still_fails_without_llm():
    from intent_judge import judge_sql_intent

    q = "Amount for Widget Alpha"
    sql = "SELECT SUM(x) FROM [noise].[orders] WHERE Product_Name = N'Widget Alpha'"
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(
            q,
            sql,
            "schema",
            use_llm=True,
            extracted_entities=["Widget Alpha"],
            entity_hit_tables=["[sales].[orders]"],
            entity_table_candidates=["[sales].[orders]"],
        )
        llm.assert_not_called()
    assert v.get("is_intent_match") is False
    assert v.get("source") == "heuristic_entity_hit_table"


def test_order_id_and_order_ID_not_in_chrono_answer():
    from answer_template import format_dynamic_answer, select_output_columns

    q = (
        "Show all orders in chronological order, with the product name "
        "and amount for each."
    )
    for id_key in ("Order_Id", "Order_ID"):
        cols = [id_key, "Order_Date", "Product_Name", "Total_Amount"]
        selected = select_output_columns(q, cols)
        assert id_key not in selected
        assert "Product_Name" in selected
        rows = [
            {
                id_key: "O1082",
                "Order_Date": "2025-01-01",
                "Product_Name": "Steel-Toe Boots",
                "Total_Amount": 260.7,
            }
        ]
        ans = format_dynamic_answer(q, rows)
        assert "O1082" not in ans
        assert "Steel-Toe Boots" in ans
        # Forced columns path (Format Auditor re-emit)
        ans2 = format_dynamic_answer(q, rows, columns=["Product_Name", "Total_Amount", "Order_Date"])
        assert "O1082" not in ans2


def test_phone_redact_spares_rating_floats():
    from data_profile import redact_pii_in_text

    prose = (
        "Face Protection: 45 orders, average customer rating 3.930952381. "
        "Gloves: 42 orders, average customer rating 3.85."
    )
    out, hits = redact_pii_in_text(prose)
    assert "[REDACTED:phone]" not in out
    assert "3.930952381" in out
    assert "phone" not in hits

    phone_line = "Call me at 555-123-4567 tomorrow."
    out2, hits2 = redact_pii_in_text(phone_line)
    assert "[REDACTED:phone]" in out2
    assert "phone" in hits2


def test_should_store_blocks_id_count_for_revenue():
    from cache_manager import should_store

    poison = {
        "query_answer": "Here's what I found:\n\nO1001: 1",
        "final_answer": {"query_answer": "Here's what I found:\n\nO1001: 1"},
    }
    assert (
        should_store(
            poison,
            termination_reason="pipeline_sql_template",
            question="Which brand product has generated the highest total revenue?",
        )
        is False
    )
    ok = {
        "query_answer": "Tyvek Coveralls generated **12000** in total revenue.",
        "final_answer": {
            "query_answer": "Tyvek Coveralls generated **12000** in total revenue."
        },
    }
    assert (
        should_store(
            ok,
            termination_reason="pipeline_sql_template",
            question="Which brand product has generated the highest total revenue?",
        )
        is True
    )


def test_format_auditor_reaudit_hook_in_orchestrator():
    text = (
        Path(__file__).resolve().parents[1] / "orchestrator.py"
    ).read_text(encoding="utf-8")
    assert "Format Auditor: second pass" in text
    assert "forcing asked columns" in text


def test_pick_shape_skips_paymentish_for_order_amount():
    from unittest.mock import MagicMock

    from schema_linker import pick_shape_aware_candidate

    cat = MagicMock()
    cat.resolve_table_key = MagicMock(side_effect=lambda s, t: (s, t))
    cat.has_table = MagicMock(return_value=True)
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")

    def _cols(sch, tbl):
        if tbl == "Payments":
            return {"Refund_Amount", "Total Invoice Amount", "Order_ID"}
        if tbl == "Orders":
            return {"Product_Name", "Total_Amount", "Order_Date"}
        return set()

    cat.columns = MagicMock(side_effect=_cols)
    prefer, shape_cols = pick_shape_aware_candidate(
        "What is the total order amount for Widget Alpha?",
        ["[Intellitag_data].[Payments]", "[s].[Orders]"],
        catalog=cat,
    )
    assert prefer == "[s].[Orders]"
    assert any("amount" in c.lower() for c in shape_cols)

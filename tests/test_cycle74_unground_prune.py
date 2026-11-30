"""Cycle 74: prune-only-when-grounded, soft brands, shape pin, agg intent, empty repair."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


def test_prompt_full_when_ungrounded_pruned_when_grounded():
    from schema_linker import build_data_architect_prompt

    cat = MagicMock()
    cat.tables = {
        ("sales", "orders"): {"product_name", "amount"},
        ("noise", "junk"): {"x"},
    }
    cat.has_table = MagicMock(return_value=True)
    cat.resolve_table_key = MagicMock(side_effect=lambda s, t: (s, t))
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")
    cat.columns = MagicMock(return_value=["product_name", "amount"])
    cat.approx_row_count = MagicMock(return_value=100)
    cat.is_shadow_table = MagicMock(return_value=False)

    full_ctx = (
        "Table: [noise].[junk] | Columns: [x] | Rows: 9\n"
        "Table: [sales].[orders] | Columns: [amount] | Rows: 100"
    )
    with (
        patch("schema_linker._is_catalog_noise", return_value=False),
        patch("schema_linker._all_fk_lines", return_value=[]),
        patch("sql_catalog.get_catalog", return_value=cat),
    ):
        with patch(
            "schema_linker.build_entity_table_candidates",
            return_value=["[sales].[orders]"],
        ):
            ungrounded = build_data_architect_prompt(
                SimpleNamespace(
                    extracted_entities=["Acme"],
                    catalog_context=full_ctx,
                    schema_ddl="",
                    entity_hit_block="(none)",
                    entity_hit_tables=[],
                    entity_table_candidates=["[sales].[orders]"],
                    categorical_samples={},
                    grounding_block="",
                    chat_history=[],
                    user_question="Highest revenue for Acme?",
                )
            )
        grounded = build_data_architect_prompt(
            SimpleNamespace(
                extracted_entities=["Acme"],
                catalog_context=full_ctx,
                schema_ddl="",
                entity_hit_block="hit",
                entity_hit_tables=["[sales].[orders]"],
                entity_table_candidates=["[sales].[orders]"],
                categorical_samples={},
                grounding_block="",
                chat_history=[],
                user_question="Highest revenue for Acme?",
            )
        )
    # Cycle 75: ungrounded → ranked top-K (not forced full dump, not grounded prune).
    assert "PRUNED DATABASE CATALOG" not in ungrounded
    assert "RANKED TOP-K DATABASE CATALOG" in ungrounded
    assert "[sales].[orders]" in ungrounded
    assert "[noise].[junk]" not in ungrounded
    assert "PRUNED DATABASE CATALOG" in grounded
    assert "[noise].[junk]" not in grounded


def test_soft_brand_dupont_like_against_dupoint_schema():
    from schema_linker import extract_soft_brand_entities

    cat = MagicMock()
    cat.tables = {("dupoint_email_data", "Orders"): {"Product_Name", "Total_Amount"}}
    brands = extract_soft_brand_entities(
        "Which Dupont product has generated the highest total revenue?",
        cat,
        samples_map={},
        existing=[],
    )
    assert any(b.lower() == "dupont" for b in brands)


def test_orchestrator_refreshes_entities_after_attach():
    text = (Path(__file__).resolve().parents[1] / "orchestrator.py").read_text(
        encoding="utf-8"
    )
    idx_attach = text.index("attach_entity_hit_hints")
    # First call site in SQL path — after it must re-read extracted_entities.
    after = text[idx_attach : idx_attach + 800]
    assert "extracted_entities" in after
    assert "entities = list(" in after or "entities = list(getattr(sql_ctx" in after


def test_shape_aware_pin_prefers_metric_columns():
    from schema_linker import pick_shape_aware_candidate

    cat = MagicMock()
    cat.resolve_table_key = MagicMock(side_effect=lambda s, t: (s, t))
    cat.has_table = MagicMock(return_value=True)
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")

    def _cols(sch, tbl):
        if tbl == "Customer_info":
            return {"Order_ID", "Customer_Name"}
        if tbl == "Orders":
            return {"Product_Name", "Total_Amount"}
        return set()

    cat.columns = MagicMock(side_effect=_cols)
    prefer, shape_cols = pick_shape_aware_candidate(
        "Which brand product has generated the highest total revenue?",
        ["[s].[Customer_info]", "[s].[Orders]"],
        catalog=cat,
    )
    assert prefer == "[s].[Orders]"
    assert any("amount" in c.lower() for c in shape_cols)


def test_intent_revenue_vs_count_not_heuristic_pass():
    from intent_judge import judge_sql_intent

    q = "Which product has generated the highest total revenue?"
    sql = (
        "SELECT TOP (1) [Order_ID], COUNT(*) AS [Order_Count] "
        "FROM [s].[Customer_info] GROUP BY [Order_ID] ORDER BY [Order_Count] DESC"
    )
    with patch("intent_judge._run_intent_llm") as llm:
        v = judge_sql_intent(q, sql, "schema", use_llm=True)
        # Heuristic should reject before LLM.
        llm.assert_not_called()
    assert v.get("is_intent_match") is False
    assert v.get("source") == "heuristic_agg_mismatch"


def test_empty_repair_retries_on_zero_char():
    text = (Path(__file__).resolve().parents[1] / "orchestrator.py").read_text(
        encoding="utf-8"
    )
    assert "empty_table_repair_tries" in text
    assert "Empty-result repair 0-char" in text
    assert "pick_shape_aware_candidate" in text
    linker = (
        Path(__file__).resolve().parents[1] / "schema_linker.py"
    ).read_text(encoding="utf-8")
    assert "Architect catalog top_k=" in linker
    assert "Architect catalog full (ungrounded)" in linker
    assert "Soft brand entities: (none)" in (
        Path(__file__).resolve().parents[1] / "schema_linker.py"
    ).read_text(encoding="utf-8")

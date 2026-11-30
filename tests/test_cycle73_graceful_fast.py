"""Cycle 73: graceful allowlist, pruned catalog, soft brands, repair rebind."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import API_unified as api


def test_probe_total_wall_default():
    assert float(api.ENTITY_PROBE_TOTAL_WALL_S) == 6.0


def test_architect_prompt_pruned_and_soft_prefer():
    from schema_linker import build_catalog_context_for_tables, build_data_architect_prompt

    cat = MagicMock()
    cat.tables = {
        ("sales", "orders"): {"product_name", "amount"},
        ("sales", "items"): {"sku"},
        ("noise", "junk"): {"x"},
        ("other", "big"): {"y"},
    }
    cat.has_table = MagicMock(return_value=True)
    cat.resolve_table_key = MagicMock(side_effect=lambda s, t: (s, t))
    cat.bracketed = MagicMock(side_effect=lambda s, t: f"[{s}].[{t}]")
    cat.columns = MagicMock(return_value=["product_name", "amount"])
    cat.approx_row_count = MagicMock(return_value=100)
    cat.is_shadow_table = MagicMock(return_value=False)

    with (
        patch("schema_linker._is_catalog_noise", return_value=False),
        patch("schema_linker._all_fk_lines", return_value=[]),
        patch("sql_catalog.get_catalog", return_value=cat),
    ):
        pruned = build_catalog_context_for_tables(
            cat, ["[sales].[orders]", "[sales].[items]"]
        )
        assert "[sales].[orders]" in pruned
        assert "[noise].[junk]" not in pruned
        assert "pruned" in pruned.lower()

        # Cycle 75: hits empty → ranked top-K (ungrounded); prune only when grounded.
        ctx = SimpleNamespace(
            extracted_entities=["Widget Alpha"],
            catalog_context=(
                "FULL DUMP Table: [noise].[junk] | Columns: [x] | Rows: 1\n"
                "Table: [other].[big] | Columns: [y] | Rows: 1\n"
                "Table: [sales].[orders] | Columns: [amount] | Rows: 10"
            ),
            schema_ddl="",
            entity_hit_block="(none)",
            entity_hit_tables=[],
            entity_table_candidates=["[sales].[orders]", "[sales].[items]"],
            categorical_samples={},
            grounding_block="",
            chat_history=[],
            user_question="What is the amount for Widget Alpha?",
        )
        with patch(
            "schema_linker.build_entity_table_candidates",
            return_value=["[sales].[orders]", "[sales].[items]"],
        ):
            prompt = build_data_architect_prompt(ctx)
    assert (
        "RANKED TOP-K DATABASE CATALOG" in prompt
        or "FULL DATABASE CATALOG" in prompt
        or "FULL DUMP" in prompt
    )
    assert "PRUNED DATABASE CATALOG" not in prompt
    assert "Prefer CANDIDATE TABLES as ranked hints" in prompt
    assert "hard lock" in prompt.lower()
    assert "allowlist is HARD" not in prompt

    # Grounded hits → still prune.
    with (
        patch("schema_linker._is_catalog_noise", return_value=False),
        patch("schema_linker._all_fk_lines", return_value=[]),
        patch("sql_catalog.get_catalog", return_value=cat),
    ):
        ctx2 = SimpleNamespace(
            extracted_entities=["Widget Alpha"],
            catalog_context="FULL DUMP [noise].[junk] should disappear",
            schema_ddl="",
            entity_hit_block='hit',
            entity_hit_tables=["[sales].[orders]"],
            entity_table_candidates=["[sales].[orders]", "[sales].[items]"],
            categorical_samples={},
            grounding_block="",
            chat_history=[],
            user_question="What is the amount for Widget Alpha?",
        )
        prompt2 = build_data_architect_prompt(ctx2)
    assert "PRUNED DATABASE CATALOG" in prompt2
    assert "[noise].[junk]" not in prompt2


def test_needs_semantic_forces_when_ungrounded_even_with_candidates():
    """Cycle 76: soft allowlist means Intent LLM must still run when hits empty."""
    from intent_judge import _needs_semantic_intent_llm

    assert (
        _needs_semantic_intent_llm(
            "amount for Widget Alpha",
            "SELECT 1",
            extracted_entities=["Widget Alpha"],
            entity_hit_tables=[],
            entity_table_candidates=["[sales].[orders]"],
        )
        is True
    )
    assert (
        _needs_semantic_intent_llm(
            "amount for Widget Alpha",
            "SELECT 1",
            extracted_entities=["Widget Alpha"],
            entity_hit_tables=[],
            entity_table_candidates=[],
        )
        is True
    )
    # Grounded hits → no force from ungrounded rule alone.
    assert (
        _needs_semantic_intent_llm(
            "amount for Widget Alpha",
            "SELECT SUM(x) FROM t WHERE x = N'Widget Alpha'",
            extracted_entities=["Widget Alpha"],
            entity_hit_tables=["[sales].[orders]"],
            entity_table_candidates=["[sales].[orders]"],
        )
        is False
    )


def test_soft_brand_matches_schema_token():
    from schema_linker import extract_soft_brand_entities

    cat = MagicMock()
    cat.tables = {("dupoint_email_data", "Orders"): {"Product_Name"}}
    brands = extract_soft_brand_entities(
        "Which Dupont product has the highest revenue?",
        cat,
        samples_map={},
        existing=[],
    )
    assert any(b.lower().startswith("dupont") for b in brands)


def test_orchestrator_has_pin_and_rebind():
    text = (Path(__file__).resolve().parents[1] / "orchestrator.py").read_text(
        encoding="utf-8"
    )
    # Cycle 78: ungrounded hard pin replaced by soft-merge (keep Architect table).
    assert "allowlist_soft_merge" in text or "Allowlist soft-merge" in text
    assert "_rebind_q_from_sg" in text
    assert "Validation repair rebound SQL" in text
    assert "Entity_not_found softened" in text


def test_probe_retry_respects_total_wall_source():
    text = (Path(__file__).resolve().parents[1] / "schema_linker.py").read_text(
        encoding="utf-8"
    )
    assert "ENTITY_PROBE_TOTAL_WALL_S" in text or "_entity_probe_total_wall_s" in text
    assert "total wall exhausted" in text
    assert "build_catalog_context_for_tables" in text
    assert "extract_soft_brand_entities" in text

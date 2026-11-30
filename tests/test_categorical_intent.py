"""Cycle 66: categorical filters, case-insensitive intent, fuzzy samples."""
from __future__ import annotations

from intent_judge import (
    _entities_for_where_check,
    _sql_entity_in_where,
    judge_sql_intent,
)
from schema_grounding import fuzzy_match_sample, is_categorical_column
from schema_linker import build_catalog_context, build_data_architect_prompt
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_europe_filter_not_false_rejected():
    q = "How many of our clients are in Europe?"
    sql = (
        "SELECT COUNT(*) AS Total_Clients_In_Region "
        "FROM [ase].[clients] "
        "WHERE [ase].[clients].[region] IN (N'Europe')"
    )
    # Must NOT treat 'our clients are in Europe' as the required WHERE phrase.
    assert _entities_for_where_check(q, ["Europe"]) == ["Europe"]
    assert _sql_entity_in_where(sql, "Europe") is True
    assert _sql_entity_in_where(sql, "europe") is True  # case-insensitive
    v = judge_sql_intent(
        q,
        sql,
        "schema",
        use_llm=False,
        extracted_entities=["Europe"],
    )
    assert v.get("is_intent_match") is True


def test_intent_timeout_allows_when_heuristics_clean(monkeypatch):
    from network_wall import AgentTurnTimeout

    monkeypatch.setattr("API_unified.SQL_INTENT_JUDGE_ENABLED", True, raising=False)
    monkeypatch.setattr("API_unified.SQL_INTENT_JUDGE_USE_LLM", True, raising=False)

    def _boom(*_a, **_k):
        raise AgentTurnTimeout("timeout")

    monkeypatch.setattr("network_wall.run_wall_bounded", _boom, raising=False)
    v = judge_sql_intent(
        "How many employees do we have in total?",
        "SELECT COUNT(*) AS Total_Employees FROM [dbo].[employees]",
        "schema",
        use_llm=True,
        extracted_entities=[],
    )
    assert v.get("is_intent_match") is True
    # Cycle 70: COUNT(*) + clean heuristics → skip LLM (no timeout source).
    assert v.get("source") in (
        "heuristic_pass",
        "llm_timeout_heuristic_pass",
    )


def test_fuzzy_match_sample_case_and_typo():
    samples = ["Europe", "Asia", "North America"]
    assert fuzzy_match_sample("europe", samples) == "Europe"
    assert fuzzy_match_sample("EUROPE", samples) == "Europe"
    assert fuzzy_match_sample("Eurpoe", samples) == "Europe"  # light typo
    assert is_categorical_column("region")
    assert is_categorical_column("Category")
    assert not is_categorical_column("Product_Name")


def test_catalog_context_includes_samples_block():
    cat = golden_dupont_catalog()
    samples = {
        "[dupoint_email_data].[Orders]": {
            "Category": ["PPE", "Accessories"],
        }
    }
    ctx = build_catalog_context(cat, categorical_samples=samples)
    assert "Samples:" in ctx
    assert "PPE" in ctx


def test_architect_prompt_mentions_case_insensitive_samples():
    from context_manager import ContextManager

    cat = golden_dupont_catalog()
    ctx = ContextManager.build("clients in Europe", catalog=cat)
    ctx.extracted_entities = ["Europe"]
    ctx.entity_hit_block = '- "Europe" found in: [ase].[clients]'
    prompt = build_data_architect_prompt(ctx)
    assert "case-insensitive" in prompt.lower() or "Samples" in prompt
    assert "Europe" in prompt

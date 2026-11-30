"""Cycle 90: fast path (template Insight / skip no-entity probes) + Boots≠Gloves pin."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import API_unified as api
from insight_prompt import (
    prefer_template_insight_first,
    question_is_simple_aggregate,
)
from schema_grounding import fuzzy_match_sample
from schema_linker import attach_entity_hit_hints


def test_cache_epoch_c90():
    assert "c90" in str(api.PIPELINE_CACHE_EPOCH)


def test_simple_aggregate_template_first_even_if_insight_preferred(monkeypatch):
    monkeypatch.setattr(api, "INSIGHT_LLM_PREFERRED", True)
    assert question_is_simple_aggregate("How many employees do we have in total?")
    assert prefer_template_insight_first("How many employees do we have in total?")
    assert prefer_template_insight_first("What is the total order amount for X?")
    assert prefer_template_insight_first("Explain why orders dropped") is False


def test_fuzzy_boots_does_not_match_gloves():
    samples = [
        "Chemical-Resistant Gloves",
        "Kevlar® Gloves",
        "Chemical Resistant Boots",
    ]
    assert fuzzy_match_sample("Chemical Resistant Boots", samples) == (
        "Chemical Resistant Boots"
    )
    # When Boots is absent, must NOT steal Gloves via high SequenceMatcher ratio.
    samples_no_boots = ["Chemical-Resistant Gloves", "Kevlar® Gloves", "Tyvek Suit"]
    assert fuzzy_match_sample("Chemical Resistant Boots", samples_no_boots) is None
    # TM fold still works for same last token.
    assert fuzzy_match_sample("Kevlar Gloves", samples) == "Kevlar® Gloves"


def test_attach_entity_hit_hints_skips_when_no_entities():
    calls = {"samples": 0}

    def _boom_collect(*_a, **_k):
        calls["samples"] += 1
        raise AssertionError("must not collect samples when no entities")

    ctx = SimpleNamespace(
        extracted_entities=[],
        user_question="How many employees do we have in total?",
        entity_table_candidates=[],
    )
    stub_cat = SimpleNamespace(
        # soft-brand path may touch catalog; keep inert
    )
    with (
        patch(
            "schema_linker.extract_soft_brand_entities",
            return_value=[],
        ),
        patch(
            "schema_linker.collect_categorical_samples",
            side_effect=_boom_collect,
        ),
        patch(
            "schema_linker.collect_entity_vocab_samples",
            side_effect=_boom_collect,
        ),
        patch("schema_linker.get_catalog", return_value=stub_cat),
    ):
        out = attach_entity_hit_hints(ctx, catalog=stub_cat, fetch_fn=lambda _s: None)
    assert out == {}
    assert calls["samples"] == 0
    assert getattr(ctx, "entity_probe_reason", "") == "no_entities"


def test_s1_timeout_default_tightened():
    assert float(api.S1_SAFETY_TIMEOUT_S) <= 1.0


def test_orchestrator_and_insight_source_locks():
    insight = Path("insight_prompt.py").read_text(encoding="utf-8")
    assert "question_is_simple_aggregate" in insight
    linker = Path("schema_linker.py").read_text(encoding="utf-8")
    assert "Entity probes skipped (no_entities)" in linker
    ground = Path("schema_grounding.py").read_text(encoding="utf-8")
    assert "_last_token_compatible" in ground

"""Cycle 67: Did you mean… + generalized case/typo clarification."""
from __future__ import annotations

from question_clarify import (
    apply_clarification_to_response,
    entity_corrections,
    prepend_did_you_mean,
    rewrite_question_with_corrections,
)
from schema_grounding import fuzzy_match_sample
from schema_linker import resolve_entities_to_catalog_spelling


def test_fuzzy_any_entity_not_just_region():
    products = ["Kevlar Gloves", "Steel-Toe Boots", "Chemical Resistant Boots"]
    assert fuzzy_match_sample("kevlar gloves", products) == "Kevlar Gloves"
    assert fuzzy_match_sample("KEVLAR GLOVES", products) == "Kevlar Gloves"
    assert fuzzy_match_sample("Kevlar Glvoes", products) == "Kevlar Gloves"
    regions = ["Europe", "Asia Pacific"]
    assert fuzzy_match_sample("asia pacific", regions) == "Asia Pacific"


def test_resolve_entities_returns_corrections():
    samples = {
        "[ase].[clients]": {"region": ["Europe", "Asia"]},
        "[x].[products]": {"Product_Name": ["Kevlar Gloves"]},
    }
    resolved, corr = resolve_entities_to_catalog_spelling(
        ["europe", "Kevlar Glvoes"], samples
    )
    assert "Europe" in resolved
    assert "Kevlar Gloves" in resolved
    assert ("europe", "Europe") in corr
    assert any(a.lower().startswith("kevlar") and b == "Kevlar Gloves" for a, b in corr)


def test_did_you_mean_block_and_apply():
    q = "How many of our clients are in europe?"
    clar = rewrite_question_with_corrections(q, [("europe", "Europe")])
    assert "Europe" in clar
    assert "europe" not in clar.replace("Europe", "")
    body = "There are **3** clients in Europe."
    out = prepend_did_you_mean(body, clar)
    assert out.startswith("_Did you mean:")
    assert "Europe" in out
    assert "There are **3**" in out

    class _Ctx:
        question = q
        extra = {
            "clarified_question": clar,
            "entity_corrections": [("europe", "Europe")],
        }

    resp = apply_clarification_to_response(
        {"query_answer": body, "final_answer": {"query_answer": body}},
        _Ctx(),
    )
    assert "Did you mean" in resp["query_answer"]
    assert "Did you mean" in resp["final_answer"]["query_answer"]


def test_entity_corrections_helper():
    assert entity_corrections(["europe", "Asia"], ["Europe", "Asia"]) == [
        ("europe", "Europe")
    ]

"""Cycle 58: multi-agent specialists (extractor / architect / auditor / docs)."""
from __future__ import annotations

from unittest.mock import patch

from context_manager import ContextManager
from entity_extractor import extract_entities_regex, run_entity_extractor
from llm_answer_maker import build_docs_synthesizer_prompt
from schema_linker import parse_architect_json, probe_entities_in_catalog
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_context_manager_holds_full_catalog_and_slots():
    cat = golden_dupont_catalog()
    ctx = ContextManager.build("total for Kevlar Gloves?", catalog=cat)
    assert "tables" in ctx.full_catalog
    assert ctx.full_catalog["table_count"] >= 1
    assert any("Orders" in k for k in ctx.full_catalog["tables"])
    ctx.set_architect_result(
        selected_table="[dupoint_email_data].[Orders]",
        sql="SELECT 1",
    )
    assert ctx.selected_table.endswith("Orders]")
    assert ctx.generated_sql == "SELECT 1"


def test_entity_extractor_regex_and_run():
    q = "What is the combined order amount for Chemical Resistant Boots and Kevlar Gloves?"
    ents = extract_entities_regex(q)
    low = {e.lower() for e in ents}
    assert "chemical resistant boots" in low
    assert "kevlar gloves" in low

    ctx = ContextManager(user_question=q)
    with patch("entity_extractor.extract_entities_llm", return_value=None):
        out = run_entity_extractor(ctx, use_llm=False)
    assert out == ctx.extracted_entities
    assert "Kevlar Gloves" in out or any("kevlar" in e.lower() for e in out)


def test_parse_architect_json_and_entity_not_found():
    raw = (
        '{"selected_table": "[dupoint_email_data].[Orders]", '
        '"sql": "SELECT SUM(Total_Amount) FROM [dupoint_email_data].[Orders]"}'
    )
    parsed = parse_architect_json(raw)
    assert "Orders" in parsed["selected_table"]
    assert "SELECT" in parsed["sql"].upper()

    miss = parse_architect_json(
        '{"selected_table": null, "sql": null, "entity_not_found": true}'
    )
    assert miss["entity_not_found"] is True


def test_probe_entities_fail_open_without_fetch():
    cat = golden_dupont_catalog()
    ok, missing = probe_entities_in_catalog(
        ["N95 Masks"], cat, fetch_fn=None
    )
    # No live fetch / probe disabled → fail-open
    assert ok is True
    assert missing == []


def test_docs_synthesizer_prompt_grounded():
    prompt = build_docs_synthesizer_prompt(
        user_question="What is the return policy for Kevlar gloves?",
        passages={"docs": ["Returns within 30 days."]},
    )
    assert "Policy Synthesizer" in prompt
    assert "ONLY the provided passages" in prompt or "ONLY the passages" in prompt
    assert "Not found in documents" in prompt

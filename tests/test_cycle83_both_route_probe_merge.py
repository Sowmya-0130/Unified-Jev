"""Cycle 83: false Both on document type; probe fine shape; Auditor plural; merge hygiene."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import API_unified as api
from both_answer import _extract_sql_metric, _sql_answer_is_failure, merge_both_responses
from dual_route import coerce_sql_only_route, infer_dual_route
from intent_judge import _sql_entity_in_where_relaxed, judge_sql_intent
from schema_linker import (
    pick_shape_aware_candidate,
    question_shape_col_tokens,
    question_wants_document_fine,
)


def test_cache_epoch_c83():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c83", "c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_document_type_is_not_both_route():
    q = "What is the total fine amount by document type?"
    with patch("dual_route.catalog_supports_sql", return_value=True):
        assert infer_dual_route(q) is None
        assert coerce_sql_only_route(q, "Both-independent") == "SQL-based"


def test_documentation_returns_still_both():
    q = (
        "What is the total amount spent on Kevlar Gloves, "
        "and what does the documentation say about returns for those products?"
    )
    with patch("dual_route.catalog_supports_sql", return_value=True):
        assert infer_dual_route(q) == "Both-independent"
        assert coerce_sql_only_route(q, "Both-independent") is None


def test_shape_tokens_include_fine_document():
    toks = question_shape_col_tokens(
        "What is the total fine amount for Late Rent Payment Notices?"
    )
    assert "fine" in toks
    assert "document" in toks or "notice" in toks or "notices" in toks


def test_entity_not_found_soften_no_products_pin_pattern():
    """Orchestrator must not force shortlist[0] when shape gate is empty."""
    from pathlib import Path

    text = Path("orchestrator.py").read_text(encoding="utf-8")
    assert "never force shortlist[0]" in text or "NEVER force shortlist[0]" in text
    assert "expand_shape_candidates_from_catalog" in text
    assert "prefer = prefer or (_cands[0]" not in text
    assert "prefer = _cands[0] if _cands else \"\"" not in text


def test_auditor_accepts_soft_plural_where():
    sql = (
        "SELECT SUM([fine_amount]) FROM [dbo].[AMH_Data] "
        "WHERE LOWER([document_type]) = LOWER(N'Late Rent Payment Notice')"
    )
    assert _sql_entity_in_where_relaxed(
        sql,
        "Late Rent Payment Notices",
        entity_corrections=[
            ("Late Rent Payment Notices", "Late Rent Payment Notice")
        ],
    )
    verdict = judge_sql_intent(
        "What is the total fine amount for Late Rent Payment Notices?",
        sql,
        schema="",
        use_heuristic=True,
        use_llm=False,
        extracted_entities=["Late Rent Payment Notices"],
        entity_corrections=[
            ("Late Rent Payment Notices", "Late Rent Payment Notice")
        ],
    )
    assert verdict.get("source") != "heuristic_entity"
    assert verdict.get("is_intent_match") is not False


def test_merge_hides_honest_sql_stub(monkeypatch):
    """Cycle 83/85: raw fail stub is not a metric; with docs → soft DB note (not silence)."""
    monkeypatch.setattr(api, "MERGE_NODE_ENABLED", False)
    assert _sql_answer_is_failure(
        "I couldn't pin down exact numbers for that. Could you rephrase or add a bit more detail?"
    )
    sql_resp = {
        "query_answer": (
            "_Did you mean: **Kevlar Glove**?_\n\n"
            "I couldn't pin down exact numbers for that. Could you rephrase or add a bit more detail?"
        ),
        "final_answer": {
            "query_answer": (
                "I couldn't pin down exact numbers for that. "
                "Could you rephrase or add a bit more detail?"
            )
        },
        "searched_tables": ["[dbo].[Orders]"],
    }
    sem_resp = {
        "llm_answer": "Returns are accepted within 30 days of purchase.",
        "final_answer": {
            "llm_answer": "Returns are accepted within 30 days of purchase."
        },
    }
    assert _extract_sql_metric(sql_resp) == ""
    merged = merge_both_responses(
        "spent on X and documentation about returns?",
        sql_resp,
        sem_resp,
    )
    # Cycle 85: soft DB note kept beside docs (not docs-only silence).
    assert merged.get("query_answer")
    assert "did you mean" not in (merged.get("query_answer") or "").lower()
    assert "matching numbers" in (merged.get("query_answer") or "").lower()
    bodies = " ".join(s.get("body") or "" for s in (merged.get("both_sections") or []))
    assert "30 days" in bodies.lower() or "returns" in (merged.get("llm_answer") or "").lower()


def test_pick_shape_prefers_fine_document_table():
    cols = {
        ("dbo", "GCC"): ["domain", "fine_exposure_inr"],
        ("dbo", "AMH"): ["document_type", "fine_amount"],
        ("retail", "Products"): ["product_name", "price"],
    }
    stub = SimpleNamespace(
        resolve_table_key=lambda sch, tbl: (sch, tbl),
        has_table=lambda sch, tbl: (sch, tbl) in cols,
        columns=lambda sch, tbl: list(cols.get((sch, tbl), [])),
        bracketed=lambda sch, tbl: f"[{sch}].[{tbl}]",
    )
    q = "What is the total fine amount by document type?"
    assert question_wants_document_fine(q)
    prefer, _ = pick_shape_aware_candidate(
        q,
        ["[retail].[Products]", "[dbo].[GCC]", "[dbo].[AMH]"],
        catalog=stub,  # type: ignore[arg-type]
    )
    assert prefer == "[dbo].[AMH]"

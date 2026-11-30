"""Cycle 84: never shortlist[0]; DOC weak-word SQL; product/expense shape; clar hygiene."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import API_unified as api
from dual_route import coerce_sql_only_route, infer_dual_route
from question_clarify import apply_clarification_to_response
from schema_linker import (
    catalog_shape_score,
    expand_shape_candidates_from_catalog,
    pick_shape_aware_candidate,
    question_has_strong_shape,
    question_wants_product_amount,
)


def test_cache_epoch_c84():
    assert str(api.PIPELINE_CACHE_EPOCH) in ("c84", "c85", "c86", "c87", "c88", "c89", "c90")


def test_never_force_shortlist0_in_orchestrator():
    text = Path("orchestrator.py").read_text(encoding="utf-8")
    assert "prefer = _cands[0] if _cands else \"\"" not in text
    assert "prefer = remaining[0]" not in text
    assert "prefer2 = prefer2 or still[0]" not in text
    assert "no shape-fit pin" in text or "no shape-fit pin" in text.replace("—", "-")
    assert "expand_shape_candidates_from_catalog" in text


def test_return_rate_is_not_both():
    q = "What is the return rate by product category?"
    with patch("dual_route.catalog_supports_sql", return_value=True):
        assert infer_dual_route(q) is None
        assert coerce_sql_only_route(q, "Both-independent") == "SQL-based"


def test_policy_number_metric_not_both():
    q = "What is the total amount for policy number 42?"
    with patch("dual_route.catalog_supports_sql", return_value=True):
        # weak 'policy' + SQL metric → not docs leg
        assert infer_dual_route(q) is None


def test_documentation_returns_still_both():
    q = (
        "What is the total amount spent on Kevlar Gloves, "
        "and what does the documentation say about returns for those products?"
    )
    with patch("dual_route.catalog_supports_sql", return_value=True):
        assert infer_dual_route(q) == "Both-independent"


def test_strong_shape_flags():
    assert question_has_strong_shape(
        "What is the total fine amount for Late Rent Payment Notices?"
    )
    assert question_has_strong_shape(
        "What is the total amount spent on Kevlar Gloves?"
    )
    assert question_has_strong_shape(
        "What is the average expense ratio by fund category"
    )
    assert question_has_strong_shape(
        "Which departments have the largest budgets?"
    )


def test_pick_shape_empty_not_first_when_mismatch():
    cols = {
        ("retail", "Products"): ["product_name", "price"],
        ("dbo", "AMH"): ["document_type", "fine_amount"],
    }
    stub = SimpleNamespace(
        resolve_table_key=lambda sch, tbl: (sch, tbl),
        has_table=lambda sch, tbl: (sch, tbl) in cols,
        columns=lambda sch, tbl: list(cols.get((sch, tbl), [])),
        bracketed=lambda sch, tbl: f"[{sch}].[{tbl}]",
    )
    prefer, _ = pick_shape_aware_candidate(
        "What is the total fine amount by document type?",
        ["[retail].[Products]"],
        catalog=stub,  # type: ignore[arg-type]
    )
    assert prefer == ""


def test_product_amount_prefers_orderish_over_summary():
    cols = {
        ("mars", "shelf_sku_daily"): ["sku", "sales_qty"],
        ("dbo", "Orders"): ["Product_Name", "Total_Amount", "Order_Id"],
    }
    stub = SimpleNamespace(
        resolve_table_key=lambda sch, tbl: (sch, tbl),
        has_table=lambda sch, tbl: (sch, tbl) in cols,
        columns=lambda sch, tbl: list(cols.get((sch, tbl), [])),
        bracketed=lambda sch, tbl: f"[{sch}].[{tbl}]",
    )
    q = "What is the total amount spent on Kevlar Gloves?"
    assert question_wants_product_amount(q)
    prefer, _ = pick_shape_aware_candidate(
        q,
        ["[mars].[shelf_sku_daily]", "[dbo].[Orders]"],
        catalog=stub,  # type: ignore[arg-type]
    )
    assert prefer == "[dbo].[Orders]"
    sc_ord = catalog_shape_score(
        q,
        {c.lower() for c in cols[("dbo", "Orders")]},
        name_l="dbo orders",
    )
    sc_shelf = catalog_shape_score(
        q,
        {c.lower() for c in cols[("mars", "shelf_sku_daily")]},
        name_l="mars shelf_sku_daily",
    )
    assert sc_ord > sc_shelf


def test_expand_shape_pulls_catalog_fit():
    class _Cat:
        tables = [("dbo", "AMH_Data"), ("retail", "Products")]

        def columns(self, sch, tbl):
            if tbl == "AMH_Data":
                return ["document_type", "fine_amount"]
            return ["product_name", "price"]

        def bracketed(self, sch, tbl):
            return f"[{sch}].[{tbl}]"

        def is_shadow_table(self, sch, tbl):
            return False

    # Bypass noise filter via monkeypatch if needed
    from schema_linker import expand_shape_candidates_from_catalog as expand
    import schema_linker as sl

    cat = _Cat()
    with patch.object(sl, "_is_catalog_noise", return_value=False):
        out = expand(
            "What is the total fine amount by document type?",
            catalog=cat,  # type: ignore[arg-type]
            existing=["[retail].[Products]"],
            k=4,
        )
    assert any("AMH" in x for x in out)


def test_clarification_skipped_on_honest_stub():
    class _Ctx:
        question = "What is the total fine amount for Late Rent Payment Notices?"
        extra = {
            "clarified_question": "What is the total fine amount for Late Rent Payment Notice?",
            "entity_corrections": [
                ("Late Rent Payment Notices", "Late Rent Payment Notice")
            ],
        }

    resp = {
        "query_answer": (
            "I couldn't pin down exact numbers for that. "
            "Could you rephrase or add a bit more detail?"
        ),
        "final_answer": {
            "query_answer": (
                "I couldn't pin down exact numbers for that. "
                "Could you rephrase or add a bit more detail?"
            )
        },
        "exit_code": "pipeline_sql_honest_template",
    }
    out = apply_clarification_to_response(resp, _Ctx())
    assert "Did you mean" not in (out.get("query_answer") or "")

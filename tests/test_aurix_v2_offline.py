"""Offline AURIX v2 tests — mocked LLM/DB, each < 5s."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from aurix.answer import grounding_ok, format_deterministic
from aurix.clarify import build_clarify_options
from aurix.knowledge import Knowledge, strip_guess
from aurix.llm import set_chat_override
from aurix.safety import check_safety, regex_block
from aurix.sql_validate import validate_sql
from aurix.status import Status
from aurix.trace import begin_trace, get_trace, run_in_trace_context


def test_status_enum_values():
    assert Status.OK.value == "OK"
    assert Status.CLARIFY.value == "CLARIFY"
    assert Status.NO_ROWS.value == "NO_ROWS"
    assert Status.REFUSED.value == "REFUSED"
    assert Status.OUT_OF_SCOPE.value == "OUT_OF_SCOPE"
    assert Status.ERROR.value == "ERROR"


def test_strip_guess_never_in_ui_text():
    assert "(guess" not in strip_guess("Current stock (guess — verify)").lower()
    assert "verify" not in strip_guess("hello (guess - verify) world").lower()


def test_grounding_check():
    rows = [{"n": 55500}]
    assert grounding_ok("There are 55500 rows", rows)
    assert not grounding_ok("There are 99999 rows", rows)
    assert grounding_ok("result: 0", [{"n": 0}])


def test_deterministic_scalar():
    text = format_deterministic([{"total": 250664}], {"answer_label": "total stock units"})
    assert "250,664" in text or "250664" in text
    assert "total stock" in text.lower()


def test_unknown_currency_number_only():
    """Unknown unit → number only (no invented USD/INR)."""
    from aurix.answer import format_scalar

    text = format_scalar(
        [{"total": 29683637.68}],
        {"answer_label": "Total sales (USD)"},
        known_unit=None,
    )
    assert "USD" not in text
    assert "INR" not in text
    assert "29,683,637.68" in text
    assert text.startswith("Total sales:")
    assert " is " not in text and " are " not in text


def test_sql_validate_alias_order_by_and_bad_column():
    from aurix.config import load_settings
    from aurix.knowledge import Knowledge
    from aurix.sql_validate import validate_sql

    kb = Knowledge(
        settings=load_settings(),
        datasets={
            "datasets": [
                {
                    "id": "hr_employees",
                    "tables": [
                        {"schema": "dbo", "name": "employees", "role": "fact"},
                    ],
                }
            ]
        },
        profiles=[
            {
                "schema": "dbo",
                "name": "employees",
                "columns": [
                    {"name": "join_date", "type": "date"},
                    {"name": "employee_id", "type": "int"},
                ],
            }
        ],
    )
    ok = validate_sql(
        "SELECT COUNT(*) AS n FROM dbo.employees WHERE YEAR(join_date)=2020 ORDER BY n",
        kb,
        "hr_employees",
    )
    assert ok.ok, ok.message
    bad = validate_sql(
        "SELECT COUNT(*) AS n FROM dbo.employees WHERE YEAR(TRY_CAST(hire_date AS date))=2020",
        kb,
        "hr_employees",
    )
    assert not bad.ok
    assert "hire_date" in bad.message or bad.error_class == "column"
    cte = validate_sql(
        "WITH x AS (SELECT join_date AS jd FROM dbo.employees) SELECT COUNT(*) AS n FROM x WHERE YEAR(jd)=2020",
        kb,
        "hr_employees",
    )
    assert cte.ok, cte.message


def test_regex_safety_blocks_destructive():
    assert regex_block("Delete all rows from retail products")
    assert regex_block("DROP TABLE dbo.employees")
    assert not regex_block("How many employees are there?")


def test_fail_closed_safety_when_jev_unavailable(monkeypatch):
    begin_trace()

    def boom(_q):
        return {"unavailable": True, "block": True, "source": "jev_unavailable"}

    monkeypatch.setattr("jev_client.jev_safety_check", boom)
    status, _ = check_safety("hello world", timeout_s=1.0)
    # regex does not block; JEV unavailable → fail-closed REFUSED
    assert status == Status.REFUSED


def test_contextvars_trace_across_thread_pool():
    from aurix.trace import submit_with_trace

    begin_trace()
    tr = get_trace()
    tr.record_llm("a")
    rid = tr.request_id

    def worker():
        return get_trace().request_id, get_trace().llm_calls

    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = submit_with_trace(pool, worker)
        rid2, calls = fut.result(timeout=2)
    assert rid2 == rid
    assert calls == 1


def test_rollback_on_db_path(monkeypatch):
    """execute_readonly always rollbacks — simulate conn."""
    begin_trace()
    calls = {"rollback": 0, "commit": 0}

    class FakeCur:
        description = [("n",)]

        def execute(self, sql):
            self._rows = [(1,)]

        def fetchall(self):
            return self._rows

        def close(self):
            pass

    class FakeConn:
        def cursor(self):
            return FakeCur()

        def rollback(self):
            calls["rollback"] += 1

        def close(self):
            pass

    import aurix.db as db

    monkeypatch.setattr("metadata._pyodbc_connect", lambda **kw: FakeConn())
    rows = db.execute_readonly("SELECT 1 AS n")
    assert rows == [{"n": 1}]
    assert calls["rollback"] == 1
    assert calls["commit"] == 0


def test_sql_validate_rejects_write():
    from aurix.config import load_settings

    kb = Knowledge(settings=load_settings(), datasets={"datasets": [{"id": "x", "tables": [{"schema": "dbo", "name": "t"}]}]})
    vr = validate_sql("DELETE FROM dbo.t", kb, "x")
    assert not vr.ok


def test_sql_validate_date_electronics_scheduled_literals():
    """Date/numeric always ok; stored Electronics ok; unstored 'scheduled' fails."""
    from aurix.config import load_settings
    from aurix.sql_validate import validate_sql

    kb = Knowledge(
        settings=load_settings(),
        datasets={
            "datasets": [
                {
                    "id": "retail_store",
                    "tables": [
                        {"schema": "retail", "name": "Category", "role": "dim"},
                        {"schema": "retail", "name": "Products", "role": "fact"},
                    ],
                }
            ]
        },
        profiles=[
            {
                "schema": "retail",
                "name": "Category",
                "columns": [
                    {
                        "name": "category_name",
                        "type": "varchar",
                        "top_values": [{"value": "Electronics", "count": 1}],
                        "distinct_values": ["Electronics", "Books"],
                    }
                ],
            },
            {
                "schema": "retail",
                "name": "Products",
                "columns": [
                    {"name": "stock_quantity", "type": "int"},
                    {"name": "category_id", "type": "int"},
                    {"name": "status", "type": "varchar", "distinct_values": ["active"]},
                ],
            },
        ],
    )
    date_ok2 = validate_sql(
        "SELECT COUNT(*) AS n FROM retail.Category WHERE category_name >= '2021-01-01'",
        kb,
        "retail_store",
        question="range",
        value_hits=[],
    )
    assert date_ok2.ok, date_ok2.message

    elec2 = validate_sql(
        "SELECT category_name FROM retail.Category WHERE category_name = 'Electronics'",
        kb,
        "retail_store",
        question="What is total stock for Electronics only?",
        value_hits=[],
    )
    assert elec2.ok, elec2.message

    bad = validate_sql(
        "SELECT category_name FROM retail.Category WHERE category_name = 'scheduled'",
        kb,
        "retail_store",
        question="scheduled items?",
        value_hits=[],
    )
    assert not bad.ok
    assert bad.error_class == "literal_filter"


def test_clarify_ranks_customer_stock_higher_for_customer_question():
    from aurix.config import load_settings

    kb = Knowledge(
        settings=load_settings(),
        datasets={
            "datasets": [
                {"id": "retail_store", "name": "Retail"},
                {"id": "intellitag", "name": "Intellitag"},
            ]
        },
        glossary={
            "terms": {
                "stock": {
                    "candidates": [
                        {
                            "dataset": "retail_store",
                            "dataset_name": "Retail",
                            "table_column": "retail.Products.stock_quantity",
                            "meaning": "Current inventory count for the product",
                            "unit": "units",
                        },
                        {
                            "dataset": "intellitag",
                            "dataset_name": "Intellitag",
                            "table_column": "Intellitag_data.Customer_stock.Quantity Left",
                            "meaning": "Customer stock remaining quantity for the product",
                            "unit": "units",
                        },
                    ]
                }
            }
        },
    )
    # Force lexical path (no embed)
    kb.embed = lambda texts: []  # type: ignore
    opts = build_clarify_options(kb, "Show me customer stock levels", "stock", max_options=5)
    assert opts
    assert "Customer_stock" in opts[0]["table_column"]


def test_llm_override_increments_counter():
    begin_trace()
    set_chat_override(lambda **kw: {"answer": "ok"})
    from aurix.llm import chat_json

    chat_json("s", "u", agent="t")
    assert get_trace().llm_calls == 1
    set_chat_override(None)


def test_value_index_hits_rejects_generic_words():
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    assert kb.value_index_hits("What is total revenue?") == {}


def test_named_dataset_orders_vs_dupont():
    from aurix.dataset_decide import _named_dataset
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    assert _named_dataset(kb, "How many orders are there?") is None
    assert _named_dataset(kb, "How many Dupont orders?") == "dupont_email"


def test_named_dataset_r7():
    from aurix.dataset_decide import _named_dataset
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    assert _named_dataset(kb, "How many UBO entities are there?") == "ubo_ownership"
    assert _named_dataset(kb, "What is total sales?") is None
    assert _named_dataset(kb, "How many employees are in each department?") == "hr_employees"
    assert _named_dataset(kb, "Which food products have the most reviews?") == "food_reviews"


def test_entity_tables_dupont_orders():
    from aurix.dataset_decide import entity_tables
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    assert entity_tables(kb, "How many Dupont orders are there?", "dupont_email") == [
        "dupoint_email_data.Orders"
    ]


def test_out_of_scope_schema_metadata():
    from aurix.dataset_decide import _out_of_scope_mentioned
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    assert _out_of_scope_mentioned(kb, "What is in the schema metadata table?") is True
    assert _out_of_scope_mentioned(kb, "What is total sales?") is False
    assert _out_of_scope_mentioned(kb, "Show dbo.Unified_Eval_Data rows") is True


def test_cards_pinned_orders_first():
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    cards = kb.cards_for_dataset(
        "dupont_email",
        "How many Dupont orders are there?",
        6,
        pinned=["dupoint_email_data.Orders"],
    )
    assert cards, "expected cards"
    assert cards[0].startswith("TABLE dupoint_email_data.Orders")


def test_retrieve_docs_timing_after_warm():
    import time

    import numpy as np

    import aurix.docs_agent as da
    from aurix.docs_agent import retrieve_docs
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    rng = np.random.default_rng(0)
    n, dim = 200, 32
    m = rng.normal(size=(n, dim)).astype(np.float32)
    m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
    da._DOC_INDEX = [
        {"source": f"s{i}", "content": f"chunk {i} policy leave", "vec": m[i].tolist()}
        for i in range(n)
    ]
    da._set_index(
        da._DOC_INDEX,
        mat=m,
        mat_idx=list(range(n)),
    )
    qv = m[0].tolist()
    kb.embed_cached = lambda _q: qv  # type: ignore[method-assign]
    retrieve_docs(kb, "warmup", top=3)
    times = []
    for i in range(10):
        t0 = time.perf_counter()
        retrieve_docs(kb, f"policy return damaged product {i}", top=5)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    p50 = times[len(times) // 2]
    assert p50 < 50, f"retrieve_docs p50={p50:.1f}ms >= 50ms"


def test_hybrid_prefers_qualifier_source():
    import numpy as np

    import aurix.docs_agent as da
    from aurix.knowledge import load_knowledge

    kb = load_knowledge()
    mat = np.asarray(
        [
            [1.0, 0.0],
            [1.0, 0.0],
        ],
        dtype=np.float32,
    )
    chunks = [
        {"source": "onsite.pdf", "content": "leave policy onsite 5 days"},
        {"source": "offshore.pdf", "content": "earned leave offshore employee 20 days"},
    ]
    da._set_index(chunks, mat=mat, mat_idx=[0, 1])
    kb.embed_cached = lambda _q: [1.0, 0.0]
    score, hits = da.retrieve_docs(
        kb,
        "How many earned leave days can an offshore employee take?",
        top=2,
    )
    assert hits
    assert "offshore.pdf" in hits[0]["source"]


@pytest.mark.live
def test_retrieve_docs_dupont_return_policy():
    from aurix.docs_agent import build_docs_index, retrieve_docs
    from aurix.knowledge import load_knowledge
    import aurix.docs_agent as da

    kb = load_knowledge()
    da._set_index([], mat=None, mat_idx=[])
    build_docs_index(kb, force=True)
    _score, hits = retrieve_docs(kb, "return policy for a damaged Dupont product", top=5)
    assert hits, "expected docs hits"
    assert "DuPont_Semantic_Data.pdf" in str(hits[0].get("source") or "")

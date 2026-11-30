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
    assert "250664" in text
    assert "total stock" in text.lower()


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

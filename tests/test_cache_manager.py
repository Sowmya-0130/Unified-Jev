from __future__ import annotations

from unittest.mock import patch

import pytest

from cache_manager import cache_key, lookup, should_store, store


@pytest.fixture()
def _tmp_cache_db(tmp_path, monkeypatch):
    db = tmp_path / "sem.sqlite"
    monkeypatch.setenv("SEMANTIC_CACHE_ENABLED", "true")
    monkeypatch.setenv("SEMANTIC_CACHE_DB_PATH", str(db))
    import API_unified

    monkeypatch.setattr(API_unified, "SEMANTIC_CACHE_ENABLED", True, raising=False)
    monkeypatch.setattr(API_unified, "SEMANTIC_CACHE_DB_PATH", str(db), raising=False)
    import cache_manager as cm

    cm.reset_connection_state()
    yield db
    cm.reset_connection_state()


def test_cache_roundtrip(_tmp_cache_db):
    question = "Total revenue in 2025?"
    payload = {
        "final_answer": {"query_answer": "42", "llm_answer": ""},
        "query_answer": "42",
    }
    ver = "testver1"
    with patch("jev_s3_cache_version.current_s3_cache_version", return_value=ver):
        assert lookup(question) is None
        store(question, payload)
        hit = lookup(question)
    assert hit is not None
    assert hit.get("semantic_cache_hit") is True
    assert (hit.get("final_answer") or {}).get("query_answer") == "42"
    key = cache_key(question, ver)
    assert len(key) == 64


def test_cache_ttl_zero_forces_miss(_tmp_cache_db, monkeypatch):
    import API_unified

    monkeypatch.setattr(API_unified, "SEMANTIC_CACHE_TTL_HOURS", 0.0, raising=False)
    question = "TTL zero question?"
    payload = {"final_answer": {"query_answer": "9"}, "query_answer": "9"}
    ver = "ttl0"
    with patch("jev_s3_cache_version.current_s3_cache_version", return_value=ver):
        store(question, payload)
        assert lookup(question) is None


def test_cache_disabled_returns_none(monkeypatch):
    monkeypatch.setenv("SEMANTIC_CACHE_ENABLED", "false")
    import API_unified

    monkeypatch.setattr(API_unified, "SEMANTIC_CACHE_ENABLED", False, raising=False)
    assert lookup("any question") is None


def test_should_store_allowlist_and_blocks_failures():
    ok = {"query_answer": "6,405", "final_answer": {"query_answer": "6,405"}}
    assert should_store(ok, termination_reason="pipeline_sql_template") is True
    assert should_store(ok, termination_reason="pipeline_sql_completed") is True
    assert should_store(ok, termination_reason="pipeline_semantic_completed") is True
    assert should_store(ok, termination_reason="pipeline_sql_no_rows") is False
    assert should_store(ok, termination_reason="pipeline_sql_honest_template") is False
    assert should_store(ok, termination_reason="request_timeout") is False
    assert should_store(ok, termination_reason="pipeline_sql_exit") is False
    bad = {
        "query_answer": "No matching rows were found on this fresh database lookup.",
        "final_answer": {
            "query_answer": "No matching rows were found on this fresh database lookup."
        },
    }
    assert should_store(bad, termination_reason="pipeline_sql_template") is False


def test_store_skips_when_should_store_false(_tmp_cache_db):
    question = "Should not cache no rows"
    payload = {
        "query_answer": "No matching data.",
        "final_answer": {"query_answer": "No matching data."},
    }
    ver = "nosave"
    with patch("jev_s3_cache_version.current_s3_cache_version", return_value=ver):
        if should_store(payload, termination_reason="pipeline_sql_no_rows"):
            store(question, payload)
        assert lookup(question) is None
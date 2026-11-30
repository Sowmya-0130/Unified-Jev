"""Cycle 71: worker accept log + no st.cache_resource; short probe query timeout."""
from __future__ import annotations

import re
import time
from pathlib import Path
from unittest.mock import patch


def test_worker_accepted_before_core_and_no_cache_resource():
    text = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "def _get_aurix_core_for_worker" in text
    assert "worker accepted question" in text
    # Ask worker must not call Streamlit-cached _aurix_core(
    start = text.index("def _run_pipeline_in_worker")
    end = text.index("\ndef _ensure_pipeline_job", start)
    body = text[start:end]
    assert "_aurix_core(" not in body
    assert "_get_aurix_core_for_worker(" in body
    assert body.index("worker accepted") < body.index("_get_aurix_core_for_worker")


def test_entity_probe_query_timeout_default():
    import API_unified as api

    assert float(api.ENTITY_PROBE_QUERY_TIMEOUT_S) == 8.0


def test_probe_fetch_respects_short_timeout(monkeypatch):
    """Probe wrapper passes timeout_s <= ENTITY_PROBE_QUERY_TIMEOUT_S (not 60s)."""
    monkeypatch.setattr("API_unified.ENTITY_PROBE_QUERY_TIMEOUT_S", 0.15, raising=False)
    import metadata as md

    with patch.object(md, "fetch_dataframe_readonly") as mocked:
        mocked.return_value = None
        t0 = time.perf_counter()
        md.fetch_dataframe_readonly_probe("SELECT 1")
        elapsed = time.perf_counter() - t0
    assert elapsed < 1.0
    assert mocked.call_count == 1
    assert float(mocked.call_args.kwargs.get("timeout_s", 99)) <= 0.15 + 1e-6


def test_probe_fetch_stops_when_wall_exhausted(monkeypatch):
    monkeypatch.setattr("API_unified.ENTITY_PROBE_QUERY_TIMEOUT_S", 8.0, raising=False)
    import metadata as md

    past = time.perf_counter() - 1.0
    try:
        md.fetch_dataframe_readonly_probe("SELECT 1", deadline=past)
        assert False, "expected TimeoutError"
    except TimeoutError as exc:
        assert "wall" in str(exc).lower() or "exhausted" in str(exc).lower()


def test_entity_probe_start_done_logs_present():
    text = (
        Path(__file__).resolve().parents[1] / "schema_linker.py"
    ).read_text(encoding="utf-8")
    assert "Entity probes start wall=" in text
    assert "Entity probes done reason=" in text


def test_no_sync_aurix_core_before_sidebar():
    text = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    side = text.index("with st.sidebar")
    pre = text[:side]
    assert not re.search(r"^try:\s*\n\s*_aurix_core\(", pre, flags=re.MULTILINE)

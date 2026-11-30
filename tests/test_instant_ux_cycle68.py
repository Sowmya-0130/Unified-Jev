"""Cycle 68: ChatGPT-feel time-to-first-feedback (Thinking before warm; probe wall)."""
from __future__ import annotations

import re
import time

import pandas as pd

from progress_ui import STAGE_UNDERSTANDING, USER_PROGRESS_LABELS
from schema_linker import (
    collect_entity_hits,
    collect_entity_vocab_samples,
)
from tests.fixtures.catalog_golden import golden_dupont_catalog


def test_understanding_label_is_thinking():
    assert USER_PROGRESS_LABELS[STAGE_UNDERSTANDING] == "Thinking…"


def test_entity_probe_wall_default():
    import API_unified as api

    assert float(api.ENTITY_PROBE_WALL_S) == 2.0
    assert int(api.ENTITY_PROBE_MAX_TABLES) == 6


def test_collect_vocab_stops_on_probe_wall(monkeypatch):
    monkeypatch.setattr("API_unified.ENTITY_PROBE_WALL_S", 0.05, raising=False)
    cat = golden_dupont_catalog()
    calls: list[str] = []

    def slow_fetch(sql: str):
        calls.append(sql)
        time.sleep(0.06)
        return pd.DataFrame({"v": ["Europe"]})

    t0 = time.perf_counter()
    out = collect_entity_vocab_samples(
        cat,
        fetch_fn=slow_fetch,
        question="clients in Europe",
        max_tables=24,
    )
    elapsed = time.perf_counter() - t0
    # Wall ~0.05s: must not run all 24 tables × columns (would be >>1s).
    assert elapsed < 1.0
    assert len(calls) < 20
    assert isinstance(out, dict)


def test_collect_entity_hits_stops_on_probe_wall(monkeypatch):
    monkeypatch.setattr("API_unified.ENTITY_PROBE_WALL_S", 0.05, raising=False)
    cat = golden_dupont_catalog()
    calls: list[str] = []

    def slow_fetch(sql: str):
        calls.append(sql)
        time.sleep(0.06)

        class _DF:
            empty = True

        return _DF()

    t0 = time.perf_counter()
    hits, _ok = collect_entity_hits(
        ["Europe", "Kevlar Gloves", "Chemical Resistant Boots"],
        cat,
        fetch_fn=slow_fetch,
        question="clients Europe gloves boots",
        max_tables=24,
    )
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.0
    assert len(calls) < 30
    assert isinstance(hits, dict)


def test_pipeline_emits_understanding_before_bootstrap_in_source():
    """Static guard: Understanding progress precedes bootstrap_catalog in impl."""
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "aurix_core.py"
    text = src.read_text(encoding="utf-8")
    # Locate _get_final_answer_impl body markers.
    start = text.index("def _get_final_answer_impl")
    chunk = text[start : start + 4500]
    i_trace = chunk.index("Pipeline started")
    i_progress = chunk.index("emit_user_progress(STAGE_UNDERSTANDING)")
    i_boot = chunk.index("bootstrap_catalog()")
    assert i_trace < i_boot
    assert i_progress < i_boot


def test_main_pipeline_worker_helper_exists():
    """UI submits via worker helper — core warm not on Streamlit script thread."""
    import ast
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "main.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    names = {
        n.name
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert "_run_pipeline_in_worker" in names
    assert "_ensure_pipeline_job" in names
    text = src.read_text(encoding="utf-8")
    assert "importlib.reload(" not in text
    assert "_start_background_core_warm" in text
    assert "ex.submit(_run_pipeline_in_worker" in text
    # Cycle 69: no sync top-level warm call before sidebar (blank-load regression).
    side = text.index("with st.sidebar")
    pre = text[:side]
    assert not re.search(
        r"^try:\s*\n\s*_aurix_core\(",
        pre,
        flags=re.MULTILINE,
    ), "sync eager _aurix_core before sidebar blocks first paint"
    assert pre.index("def _start_background_core_warm") < side

"""Cycle 93: always-warm env + source guards (avoid importing main.py — triggers Streamlit/ODBC)."""
from __future__ import annotations

from pathlib import Path


def test_eager_warm_env_defaults():
    import API_unified as api

    assert api.AURIX_EAGER_WARM is True
    assert float(api.AURIX_WARM_TIMEOUT_S) >= 5.0
    assert float(api.AURIX_WARM_WAIT_S) >= 1.0


def test_main_always_warm_source_guards():
    text = Path(__file__).resolve().parents[1].joinpath("main.py").read_text(
        encoding="utf-8"
    )
    assert "_warm_core_once" in text
    assert "_ACTIVE_JOB" in text
    assert "AURIX_WARM_WAIT_S" in text
    assert "worker waiting for eager warm" in text
    assert "worker using warm core" in text
    assert 'trace_stdout("warming core/catalog…")' not in text
    prompt_start = text.index('if prompt := st.chat_input("Ask about your data…"')
    prompt_end = text.index("_last_user_q =", prompt_start)
    prompt_block = text[prompt_start:prompt_end]
    assert "_ensure_pipeline_job(prompt)" in prompt_block
    assert "st.session_state.messages.append" in prompt_block

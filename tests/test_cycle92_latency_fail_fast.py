"""Cycle 92: latency fail-fast — env-driven defaults, connecting stage, warm skip."""
from __future__ import annotations

from progress_ui import (
    ORDERED_STAGES,
    STAGE_CONNECTING,
    USER_PROGRESS_LABELS,
    label_for_stage,
)


def test_connecting_stage_before_database():
    assert STAGE_CONNECTING in ORDERED_STAGES
    assert ORDERED_STAGES.index(STAGE_CONNECTING) < ORDERED_STAGES.index("database")
    label = label_for_stage(STAGE_CONNECTING)
    assert label
    assert "JEV" not in label
    assert label == USER_PROGRESS_LABELS[STAGE_CONNECTING]


def test_catalog_bootstrap_skips_when_warm(monkeypatch):
    import catalog_runtime as cr

    calls = {"load": 0}

    monkeypatch.setattr(cr, "_bootstrap_done", False)
    monkeypatch.setattr(cr, "catalog_is_warm", lambda: False)

    def _fake_ensure(*, force: bool = False) -> None:
        calls["load"] += 1
        monkeypatch.setattr(cr, "catalog_is_warm", lambda: True)

    monkeypatch.setattr(cr, "ensure_catalog_warm", _fake_ensure)
    monkeypatch.setattr(cr, "start_background_catalog_refresh", lambda: None)

    cr.bootstrap_catalog()
    assert calls["load"] == 1
    cr.bootstrap_catalog()
    assert calls["load"] == 1  # second call skipped


def test_sql_odbc_retry_sleep_from_env(monkeypatch):
    import API_unified as api

    assert hasattr(api, "SQL_ODBC_RETRY_BASE_SLEEP_S")
    assert float(api.SQL_ODBC_RETRY_BASE_SLEEP_S) > 0
    assert float(api.SQL_ODBC_RETRY_BASE_SLEEP_S) < 1.0

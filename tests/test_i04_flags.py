"""JEV flags follow os.environ when reload skips dotenv (simulated restart)."""
from __future__ import annotations

import importlib
import os

from aurix import config


def test_reload_picks_up_env_flag(monkeypatch):
    """Simulate process restart: skip .env re-read so only os.environ applies."""
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("JEV_ROUTING_ENABLED", "false")
    importlib.reload(config)
    assert config.JEV_ROUTING_ENABLED is False
    monkeypatch.setenv("JEV_ROUTING_ENABLED", "true")
    importlib.reload(config)
    assert config.JEV_ROUTING_ENABLED is True
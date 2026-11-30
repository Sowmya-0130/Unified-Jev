import os
import socket

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "live: requires live Azure SQL catalog and DB")
    config.addinivalue_line(
        "markers",
        "groupchat_legacy: groupchat state_transition; excluded until approved (RUN_GROUPCHAT_TESTS=1)",
    )
    os.environ.setdefault("AURIX_BOTH_STUB", "1")


def pytest_collection_modifyitems(items):
    skip_both, skip_live, skip_gc = [], [], []
    for item in items:
        if "live" in item.keywords:
            item.add_marker(pytest.mark.timeout(900))
        if "both_integration" in item.keywords and not os.environ.get("RUN_BOTH_INTEGRATION"):
            skip_both.append(item)
        if "groupchat_legacy" in item.keywords and not os.environ.get("RUN_GROUPCHAT_TESTS"):
            skip_gc.append(item)
    if skip_both:
        m = pytest.mark.skip(reason="both_integration (set RUN_BOTH_INTEGRATION=1)")
        for item in skip_both:
            item.add_marker(m)
    if skip_gc:
        m = pytest.mark.skip(reason="groupchat_legacy (set RUN_GROUPCHAT_TESTS=1)")
        for item in skip_gc:
            item.add_marker(m)


@pytest.fixture(autouse=True)
def _live_test_env(request, monkeypatch):
    if not request.node.get_closest_marker("live"):
        yield
        return
    monkeypatch.delenv("AURIX_BOTH_STUB", raising=False)
    monkeypatch.setenv("AURIX_BOTH_STUB", "0")
    monkeypatch.setenv("PRESTAGE_WALL_S", "8")
    monkeypatch.setenv("AURIX_NETWORK_CALL_TIMEOUT_S", "45")
    import API_unified

    monkeypatch.setattr(API_unified, "PRESTAGE_WALL_S", 8.0, raising=False)
    monkeypatch.setattr(API_unified, "AURIX_NETWORK_CALL_TIMEOUT_S", 45.0, raising=False)
    monkeypatch.setenv("SEMANTIC_CACHE_ENABLED", "false")
    monkeypatch.setattr(API_unified, "SEMANTIC_CACHE_ENABLED", False, raising=False)
    # Live suites already stress Azure; keep entity/time heuristics, skip semantic LLM
    # so Intent_Judge does not consume the shared LLM budget (fail-open timeouts under load).
    monkeypatch.setenv("SQL_INTENT_JUDGE_USE_LLM", "false")
    monkeypatch.setattr(API_unified, "SQL_INTENT_JUDGE_USE_LLM", False, raising=False)
    yield


@pytest.fixture(autouse=True)
def _block_network_outside_live(request, monkeypatch):
    if request.node.get_closest_marker("live"):
        yield
        return

    # Unit tests must not hit Azure SQL for schema grounding samples / entity LLM.
    monkeypatch.setenv("SQL_GROUNDING_LIVE_ENABLED", "false")
    monkeypatch.setenv("ENTITY_EXTRACTOR_USE_LLM", "false")
    monkeypatch.setenv("ENTITY_EXISTENCE_PROBE_ENABLED", "false")
    try:
        import API_unified

        monkeypatch.setattr(API_unified, "SQL_GROUNDING_LIVE_ENABLED", False, raising=False)
        monkeypatch.setattr(API_unified, "ENTITY_EXTRACTOR_USE_LLM", False, raising=False)
        monkeypatch.setattr(API_unified, "ENTITY_EXISTENCE_PROBE_ENABLED", False, raising=False)
    except Exception:  # noqa: BLE001
        pass

    _orig_connect = socket.socket.connect

    def _guard_connect(self, address):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1", "localhost"):
            return _orig_connect(self, address)
        raise pytest.fail(f"Non-live test attempted socket.connect({address!r})")

    monkeypatch.setattr(socket.socket, "connect", _guard_connect, raising=False)

    yield
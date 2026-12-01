from __future__ import annotations


def test_production_timeout_defaults():
    """Interactive defaults: fail-fast connect/query; probes + prestage capped (Cycle 92)."""
    from aurix import config as api

    # Cycle 92 product fail-fast ceilings (raise via .env for heavy acceptance only).
    assert float(api.PRESTAGE_WALL_S) <= 4.0
    assert float(api.AURIX_NETWORK_CALL_TIMEOUT_S) >= 30.0
    assert float(api.SQL_GENERATOR_TIMEOUT_S) >= 30.0
    assert float(api.SQL_INTENT_JUDGE_LLM_TIMEOUT_S) >= 5.0
    assert api.SQL_INTENT_JUDGE_USE_LLM is True
    assert float(api.S1_SAFETY_TIMEOUT_S) <= 1.5
    assert int(api.SCHEMA_LINK_TOP_K) == 2
    assert float(api.ENTITY_PROBE_WALL_S) <= 2.0
    assert int(api.ENTITY_PROBE_MAX_TABLES) == 6
    assert float(api.ENTITY_PROBE_QUERY_TIMEOUT_S) <= 2.5
    assert float(api.ENTITY_PROBE_RETRY_WALL_S) <= 2.0
    assert float(api.ENTITY_PROBE_TOTAL_WALL_S) <= 3.0
    assert int(api.SCHEMA_CANDIDATE_TOP_K) == 8
    assert int(api.AZURE_SQL_CONNECTION_TIMEOUT) <= 8
    assert int(api.SQL_QUERY_TIMEOUT_S) <= 25
    assert int(api.REQUEST_TIMEOUT_S) <= 120
    assert float(api.SQL_ODBC_RETRY_BASE_SLEEP_S) <= 0.25
    assert api.SAFETY_LLM_MODE == "off"

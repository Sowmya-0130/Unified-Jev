from __future__ import annotations


def test_production_timeout_defaults():
    import API_unified as api

    assert float(api.PRESTAGE_WALL_S) >= 8.0
    assert float(api.AURIX_NETWORK_CALL_TIMEOUT_S) >= 30.0
    assert float(api.SQL_GENERATOR_TIMEOUT_S) >= 30.0
    assert float(api.SQL_INTENT_JUDGE_LLM_TIMEOUT_S) >= 5.0
    assert api.SQL_INTENT_JUDGE_USE_LLM is True
    assert float(api.S1_SAFETY_TIMEOUT_S) <= 1.5
    assert int(api.SCHEMA_LINK_TOP_K) == 2
    assert float(api.ENTITY_PROBE_WALL_S) == 2.0
    assert int(api.ENTITY_PROBE_MAX_TABLES) == 6
    assert float(api.ENTITY_PROBE_QUERY_TIMEOUT_S) == 8.0
    assert float(api.ENTITY_PROBE_RETRY_WALL_S) == 4.0
    assert float(api.ENTITY_PROBE_TOTAL_WALL_S) == 6.0
    assert int(api.SCHEMA_CANDIDATE_TOP_K) == 8
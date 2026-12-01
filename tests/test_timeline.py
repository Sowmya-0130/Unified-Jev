"""Offline: every answer carries a readable request timeline (who decided what)."""
from __future__ import annotations

import aurix.pipeline as p
from aurix.status import Status


def _mock(monkeypatch):
    monkeypatch.setattr(p, "warm_runtime", lambda: None)
    monkeypatch.setattr(
        p, "check_safety",
        lambda q, timeout_s: (Status.REFUSED, "blocked") if q.lower().startswith("delete") else (None, ""),
    )
    monkeypatch.setattr(p, "route_question", lambda q, **k: "SQL")
    monkeypatch.setattr(p, "retrieve_docs", lambda kb, q, top=8: (0.1, []))
    monkeypatch.setattr(
        p, "generate_sql",
        lambda kb, q, ds, **k: {"sql": "SELECT COUNT(*) AS n FROM t", "_validate": {"ok": True},
                                "plan": {"answer_label": "Rows"}},
    )
    monkeypatch.setattr(p, "execute_readonly", lambda sql, timeout_s=None: [{"n": 20}])
    monkeypatch.setenv("AURIX_TRACE_PRINT", "0")
    p.clear_pipeline_cache()


def test_refused_question_has_s1_step(monkeypatch):
    _mock(monkeypatch)
    out = p.run_pipeline("Delete all rows from retail products")
    agents = [s["agent"] for s in out["steps"]]
    assert out["status"] == "REFUSED"
    assert agents[0] == "S1 Safety (JEV)" and out["steps"][0]["decision"] == "BLOCKED"
    assert agents[-1] == "Answer"


def test_sql_question_timeline_order(monkeypatch):
    _mock(monkeypatch)
    out = p.run_pipeline("How many Dupont orders are there?")
    agents = [s["agent"] for s in out["steps"]]
    for name in ("S1 Safety (JEV)", "S4 Route (JEV)", "Dataset decision",
                 "Sql_Generator (LLM)", "Sql_tool (DB read-only)", "Answer"):
        assert name in agents, (name, agents)
    assert agents.index("S1 Safety (JEV)") < agents.index("Sql_Generator (LLM)") < agents.index("Answer")

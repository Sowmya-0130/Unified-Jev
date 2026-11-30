"""Single-turn LLM calls for the code orchestrator (no GroupChat loop)."""
from __future__ import annotations

import threading
from typing import Any

from jev_trace import mark_agent_transition


def _llm_semaphore() -> threading.Semaphore:
    from API_unified import LLM_MAX_CONCURRENT

    sem = getattr(_llm_semaphore, "_sem", None)
    if sem is None or getattr(_llm_semaphore, "_n", 0) != LLM_MAX_CONCURRENT:
        _llm_semaphore._sem = threading.Semaphore(LLM_MAX_CONCURRENT)  # type: ignore[attr-defined]
        _llm_semaphore._n = LLM_MAX_CONCURRENT  # type: ignore[attr-defined]
        sem = _llm_semaphore._sem  # type: ignore[attr-defined]
    return sem


def agent_llm_turn(agent: Any, user_prompt: str, *, sender: Any) -> str:
    name = getattr(agent, "name", None) or type(agent).__name__
    try:
        from jev_trace import trace_stdout

        trace_stdout(f"LLM turn: {name}…")
    except Exception:  # noqa: BLE001
        pass
    # Cycle 70 WS3: do NOT mark_agent_transition before the call — that attributed
    # prior probe/extractor wall to Sql_Generator (false double Sql_Generator).
    try:
        from jev_trace import reset_segment_clock

        reset_segment_clock()
    except Exception:  # noqa: BLE001
        pass
    from llm_retry import call_with_rate_limit_retry

    from network_wall import network_call_timeout_s, run_wall_bounded

    sem = _llm_semaphore()
    acquired = False

    def _do_generate() -> str:
        try:
            return agent.generate_reply(
                messages=[{"role": "user", "content": user_prompt}],
                sender=sender,
            )
        finally:
            pass

    wall_s = network_call_timeout_s()
    if name == "Sql_Generator":
        from API_unified import SQL_GENERATOR_TIMEOUT_S

        wall_s = float(SQL_GENERATOR_TIMEOUT_S)
    elif name == "Intent_Judge":
        from API_unified import SQL_INTENT_JUDGE_LLM_TIMEOUT_S

        wall_s = float(SQL_INTENT_JUDGE_LLM_TIMEOUT_S)

    try:
        sem.acquire()
        acquired = True
        reply = call_with_rate_limit_retry(
            lambda: run_wall_bounded(_do_generate, timeout_s=wall_s),
            agent_name=name,
        )
    finally:
        if acquired:
            sem.release()
    mark_agent_transition(agent)
    try:
        from jev_trace import trace_stdout

        trace_stdout(f"LLM turn: {name} done ({len(str(reply or ''))} chars)")
    except Exception:  # noqa: BLE001
        pass
    return str(reply or "")
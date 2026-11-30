from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock

from agent_runner import agent_llm_turn


def test_llm_calls_use_semaphore_not_global_lock():
    import agent_runner as ar

    from API_unified import LLM_MAX_CONCURRENT

    start = time.perf_counter()

    def slow_generate(*_a, **_k):
        time.sleep(0.08)
        return "ok"

    agent = MagicMock(name="Sql_Generator")
    agent.name = "Sql_Generator"
    agent.generate_reply = slow_generate
    sender = MagicMock()
    def run():
        agent_llm_turn(agent, "p", sender=sender)

    threads = [threading.Thread(target=run) for _ in range(min(2, LLM_MAX_CONCURRENT))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    elapsed = time.perf_counter() - start
    assert elapsed < 0.12, "parallel LLM calls should overlap (not serial global lock)"
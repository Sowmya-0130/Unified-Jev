from __future__ import annotations

import queue

import time

from ui_event_bus import attach_queue, detach_queue, drain_all, drain_for, push_progress


def test_drain_all_empties_queue_before_detach():
    q: queue.SimpleQueue = queue.SimpleQueue()
    attach_queue(q)
    try:
        push_progress("understanding")
        push_progress("answering")
        events = drain_all(q)
        assert len(events) == 2
        assert drain_all(q) == []
    finally:
        leftover = drain_all(q)
        detach_queue()
    assert leftover == []


def test_drain_for_yields_quickly_when_empty():
    q: queue.SimpleQueue = queue.SimpleQueue()
    t0 = time.perf_counter()
    events = drain_for(q, timeout_ms=100)
    elapsed = time.perf_counter() - t0
    assert events == []
    assert elapsed < 0.35


def test_drain_for_returns_queued_events():
    q: queue.SimpleQueue = queue.SimpleQueue()
    attach_queue(q)
    try:
        push_progress("understanding")
        events = drain_for(q, timeout_ms=100)
        assert len(events) == 1
        assert events[0]["stage"] == "understanding"
    finally:
        detach_queue()

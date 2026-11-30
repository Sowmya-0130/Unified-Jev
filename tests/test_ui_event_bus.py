from __future__ import annotations

import queue
import threading
from contextvars import copy_context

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


def test_progress_queues_are_isolated_across_worker_contexts():
    first: queue.SimpleQueue = queue.SimpleQueue()
    second: queue.SimpleQueue = queue.SimpleQueue()
    attach_queue(first)
    first_context = copy_context()
    attach_queue(second)
    second_context = copy_context()
    detach_queue()

    workers = [
        threading.Thread(target=first_context.run, args=(push_progress, "first")),
        threading.Thread(target=second_context.run, args=(push_progress, "second")),
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()

    assert [event["stage"] for event in drain_all(first)] == ["first"]
    assert [event["stage"] for event in drain_all(second)] == ["second"]

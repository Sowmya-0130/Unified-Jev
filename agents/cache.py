"""Semantic answer cache with a JEV S3 equivalence check.

* exact: same normalised question (+ dataset pick + data version) -> served immediately.
* semantic: embedding cosine >= cache_exact_cosine -> served; between cache_candidate_cosine and that,
  JEV S3 must confirm the two questions ask for the same answer.
* A code guard rejects any semantic match whose numbers, IDs or quoted terms differ
  ("top 5" vs "top 10", "2023" vs "2024"), whatever the similarity.
Only verified (status OK) answers are stored. Served only after S1 allows the question.
"""
from __future__ import annotations

import asyncio
import hashlib
import re
import threading
import time
from collections import OrderedDict
from typing import Any

from core.models import CacheResult
from core.trace import get_trace
from integrations.jev import get_jev

_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?|\b[A-Za-z]+\d+[A-Za-z0-9]*\b|[\"'`][^\"'`]+[\"'`]")


def _norm(question: str) -> str:
    return " ".join((question or "").lower().split()).rstrip("?.! ")


def key_for(question: str, dataset_pick: str | None, data_version: str) -> str:
    raw = f"{data_version}|{dataset_pick or ''}|{_norm(question)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def specifics(question: str) -> frozenset[str]:
    return frozenset(m.lower() for m in _TOKEN_RE.findall(question or ""))


def _cosine(a: list[float], b: list[float]) -> float:
    import math

    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class AnswerCache:
    def __init__(self, max_items: int = 512) -> None:
        self.max_items = max_items
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        return len(self._items)

    def put(self, key: str, question: str, vector: list[float] | None, dataset_pick: str | None,
            response: dict[str, Any]) -> None:
        if str(response.get("status")) != "OK":
            return
        entry = {"question": question, "vector": vector or [], "pick": dataset_pick,
                 "specifics": specifics(question), "response": dict(response), "t": time.time()}
        with self._lock:
            self._items[key] = entry
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)

    def exact(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            entry = self._items.get(key)
            if entry:
                self._items.move_to_end(key)
            return entry

    def nearest(self, vector: list[float], dataset_pick: str | None, question: str) -> tuple[float, dict | None]:
        if not vector:
            return 0.0, None
        want = specifics(question)
        best, best_entry = 0.0, None
        with self._lock:
            entries = list(self._items.values())
        for entry in entries:
            if entry["pick"] != dataset_pick or entry["specifics"] != want:
                continue
            sim = _cosine(vector, entry["vector"])
            if sim > best:
                best, best_entry = sim, entry
        return best, best_entry


CACHE = AnswerCache()


async def lookup(question: str, *, key: str, vector_task: asyncio.Task | None, dataset_pick: str | None,
                 settings: Any) -> CacheResult:
    tr = get_trace()
    t0 = time.perf_counter()

    def done(result: CacheResult) -> CacheResult:
        if result.hit:
            tr.step("S3 Cache (JEV)", "HIT", result.note, (time.perf_counter() - t0) * 1000)
        return result

    if not settings.cache_enabled or len(CACHE) == 0:
        return CacheResult(note="empty")
    entry = CACHE.exact(key)
    if entry:
        return done(CacheResult(hit=True, kind="exact", similarity=1.0, response=entry["response"],
                                note="same question answered before"))
    if vector_task is None:
        return CacheResult(note="no vector")
    try:
        vector = await asyncio.wait_for(asyncio.shield(vector_task), timeout=1.5)
    except Exception:  # noqa: BLE001 - cache is optional
        return CacheResult(note="embedding unavailable")
    sim, entry = CACHE.nearest(vector or [], dataset_pick, question)
    if entry is None or sim < settings.cache_candidate_cosine:
        return CacheResult(similarity=sim, note="miss")
    if sim >= settings.cache_exact_cosine:
        return done(CacheResult(hit=True, kind="semantic", similarity=sim, response=entry["response"],
                                note=f"near-identical question (cosine {sim:.3f})"))
    verdict = await get_jev().same_intent(question, entry["question"], timeout_s=settings.safety_timeout_s)
    if verdict.get("unavailable") or float(verdict.get("same") or 0.0) < settings.cache_jev_min:
        tr.mark("cache_s3_reject", sim=sim, same=verdict.get("same"))
        return CacheResult(similarity=sim, note="S3 says different question")
    return done(CacheResult(hit=True, kind="semantic", similarity=sim, response=entry["response"],
                            note=f"JEV S3 same intent {float(verdict['same']):.2f} (cosine {sim:.3f})"))

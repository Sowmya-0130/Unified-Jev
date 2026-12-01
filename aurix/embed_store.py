"""Embeddings: one shared client + persistent cache knowledge/cache/embeddings.jsonl."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from aurix.executor import run_with_timeout
from aurix.trace import (
    RequestDeadlineExceeded,
    record_deadline_hit,
    remaining_request_s,
    require_request_time,
)

_LOCK = threading.Lock()
_CLIENT = None
_MEM: dict[str, list[float]] = {}
_LOADED = False
_API_CALLS = 0


def api_calls() -> int:
    return _API_CALLS


def reset_api_calls() -> None:
    global _API_CALLS
    _API_CALLS = 0


def _path() -> Path:
    from aurix.config import load_settings

    p = load_settings().knowledge_dir / "cache" / "embeddings.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _key(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()


def _load() -> None:
    global _LOADED
    if _LOADED:
        return
    p = _path()
    if p.is_file():
        with p.open(encoding="utf-8") as f:
            for line in f:
                try:
                    k, v = json.loads(line)
                    _MEM[k] = v
                except Exception:  # noqa: BLE001
                    continue
    _LOADED = True


def _client():
    global _CLIENT
    if _CLIENT is None:
        from openai import AzureOpenAI
        from aurix.config import AZURE_OPENAI_API_BASE, AZURE_OPENAI_API_KEY, AZURE_OPENAI_API_VERSION

        _CLIENT = AzureOpenAI(
            api_key=AZURE_OPENAI_API_KEY,
            api_version=AZURE_OPENAI_API_VERSION,
            azure_endpoint=(AZURE_OPENAI_API_BASE or "").rstrip("/"),
            timeout=20.0,
        )
    return _CLIENT


def embed_many(texts: list[str], batch: int = 64) -> list[list[float]]:
    global _API_CALLS
    from aurix.config import AURIX_NETWORK_CALL_TIMEOUT_S, Embedding_Model

    with _LOCK:
        _load()
    out: list[list[float]] = [[] for _ in texts]
    missing: list[int] = []
    for i, t in enumerate(texts):
        v = _MEM.get(_key(t))
        if v:
            out[i] = v
        else:
            missing.append(i)
    lines: list[str] = []
    for s in range(0, len(missing), batch):
        idx = missing[s : s + batch]
        request_remaining = require_request_time("embedding call")
        budget = min(
            AURIX_NETWORK_CALL_TIMEOUT_S,
            request_remaining if request_remaining is not None else AURIX_NETWORK_CALL_TIMEOUT_S,
        )
        deadline = time.monotonic() + budget

        def _embed() -> Any:
            remaining = deadline - time.monotonic()
            request_left = remaining_request_s()
            if request_left is not None:
                if request_left <= 0:
                    record_deadline_hit("embedding call")
                    raise RequestDeadlineExceeded("request deadline exceeded before embedding call")
                remaining = min(remaining, request_left)
            if remaining <= 0:
                raise TimeoutError("embedding call deadline exceeded")
            return _client().embeddings.create(
                model=Embedding_Model,
                input=[texts[i] for i in idx],
                timeout=httpx.Timeout(
                    connect=remaining,
                    read=remaining,
                    write=remaining,
                    pool=remaining,
                ),
            )

        resp = run_with_timeout(_embed, budget)
        _API_CALLS += 1
        for j, d in enumerate(sorted(resp.data, key=lambda d: d.index)):
            i = idx[j]
            vec = list(d.embedding)
            out[i] = vec
            k = _key(texts[i])
            _MEM[k] = vec
            lines.append(json.dumps([k, vec]))
    if lines:
        with _LOCK, _path().open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return out

"""Few-shot examples for Sql_Generator: human-verified (question, SQL) pairs per dataset.

Source: knowledge/sql_examples.yaml (curated) — the UI's thumbs-up appends verified answers.
The 3 most similar examples of the same dataset are sent with each generation.
Keep golden/holdout questions OUT of this file, or the evaluation is no longer blind.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import yaml

from integrations.knowledge import Knowledge, cosine

_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {"mtime": None, "items": []}


def _path(kb: Knowledge) -> Path:
    return kb.settings.knowledge_dir / "sql_examples.yaml"


def load_examples(kb: Knowledge) -> list[dict[str, str]]:
    p = _path(kb)
    if not p.is_file():
        return []
    mtime = p.stat().st_mtime
    with _LOCK:
        if _CACHE["mtime"] != mtime:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            items = [
                {"dataset": str(i.get("dataset") or ""), "question": str(i.get("question") or ""),
                 "sql": str(i.get("sql") or "")}
                for i in (data.get("examples") or []) if isinstance(i, dict)
            ]
            _CACHE.update(mtime=mtime, items=[i for i in items if i["dataset"] and i["question"] and i["sql"]])
        return list(_CACHE["items"])


def examples_for(kb: Knowledge, question: str, dataset_id: str, k: int = 3) -> list[dict[str, str]]:
    pool = [e for e in load_examples(kb) if e["dataset"] == dataset_id]
    if not pool:
        return []
    try:
        q = kb.embed_cached(question)
        vecs = kb.embed([e["question"] for e in pool])
        ranked = sorted(zip(pool, vecs), key=lambda pv: -cosine(q, pv[1] or []))
        pool = [e for e, _ in ranked]
    except Exception:  # noqa: BLE001 - examples are optional
        pass
    return [{"question": e["question"], "sql": e["sql"]} for e in pool[:k]]


def add_example(kb: Knowledge, dataset_id: str, question: str, sql: str) -> bool:
    """Append a human-verified pair (thumbs-up in the UI). Skips duplicates."""
    if not (dataset_id and question.strip() and sql.strip()):
        return False
    p = _path(kb)
    with _LOCK:
        data = (yaml.safe_load(p.read_text(encoding="utf-8")) if p.is_file() else None) or {}
        items = list(data.get("examples") or [])
        if any(str(i.get("question", "")).strip().lower() == question.strip().lower()
               and i.get("dataset") == dataset_id for i in items if isinstance(i, dict)):
            return False
        items.append({"dataset": dataset_id, "question": question.strip(), "sql": sql.strip()})
        data["examples"] = items
        p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        _CACHE["mtime"] = None
    return True

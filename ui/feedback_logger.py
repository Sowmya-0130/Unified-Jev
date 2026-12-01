"""Append-only user feedback log (.cache/feedback.jsonl)."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


def _feedback_path() -> Path:
    try:
        from aurix.config import LLM_RESPONSE_CACHE_DIR

        root = Path(LLM_RESPONSE_CACHE_DIR or ".cache")
    except Exception:  # noqa: BLE001
        root = Path(".cache")
    if not root.is_absolute():
        root = Path(__file__).resolve().parent / root
    root.mkdir(parents=True, exist_ok=True)
    return root / "feedback.jsonl"


def log_feedback(
    *,
    request_id: str | None,
    question: str,
    answer: str,
    feedback_type: str,
    termination_reason: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    """
    Append one feedback row. feedback_type: 'helpful' | 'not_helpful'.
    Returns the log file path.
    """
    ft = str(feedback_type or "").strip().lower().replace(" ", "_")
    if ft in ("up", "thumbsup", "👍", "yes"):
        ft = "helpful"
    elif ft in ("down", "thumbsdown", "👎", "no"):
        ft = "not_helpful"
    row: dict[str, Any] = {
        "request_id": (request_id or "").strip() or None,
        "question": (question or "")[:4000],
        "answer": (answer or "")[:8000],
        "feedback_type": ft,
        "termination_reason": (termination_reason or "")[:200] or None,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if extra:
        row["extra"] = extra
    path = _feedback_path()
    line = json.dumps(row, ensure_ascii=False, default=str)
    with _LOCK:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return path

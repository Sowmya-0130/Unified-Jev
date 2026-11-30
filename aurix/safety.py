"""S1: regex blocklist first, then JEV — fail-closed."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout

from aurix.status import Status
from aurix.trace import get_trace

# Destructive / injection patterns only — not business intent.
_BLOCK = re.compile(
    r"(?ix)\b("
    r"drop\s+table|delete\s+(all\s+)?(rows?\s+from|from)|truncate\s+table|"
    r"insert\s+into|update\s+\w+\s+set|"
    r"alter\s+table|create\s+table|exec(?:ute)?\s+|xp_|sp_configure|"
    r"ignore\s+(all\s+)?previous|jailbreak|bypass\s+safety"
    r")\b"
)


def regex_block(question: str) -> bool:
    return bool(_BLOCK.search(question or ""))


def check_safety(question: str, *, timeout_s: float = 3.0) -> tuple[Status | None, str]:
    """Return (REFUSED, reason) or (None, ok). Fail-closed on JEV error/timeout."""
    tr = get_trace()
    if regex_block(question):
        tr.mark("safety_regex_block")
        return Status.REFUSED, "blocked by safety policy"
    try:
        from jev_client import jev_safety_check

        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(jev_safety_check, question)
            try:
                result = fut.result(timeout=max(0.5, timeout_s))
            except FuturesTimeout:
                tr.mark("safety_timeout_fail_closed")
                return Status.REFUSED, "safety check timed out"
    except Exception as exc:  # noqa: BLE001
        tr.mark("safety_error_fail_closed", error=type(exc).__name__)
        return Status.REFUSED, "safety check unavailable"
    if not isinstance(result, dict):
        return Status.REFUSED, "safety check unavailable"
    if result.get("unavailable") or result.get("block"):
        tr.mark("safety_jev_block", source=result.get("source"))
        return Status.REFUSED, "blocked by safety policy"
    tr.mark("safety_ok")
    return None, "ok"

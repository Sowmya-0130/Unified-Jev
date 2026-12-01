"""S1: regex blocklist first, then JEV — TimeoutError propagates for retry."""
from __future__ import annotations

import re

from aurix.executor import run_with_timeout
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
    """Return (REFUSED, reason) or (None, ok). TimeoutError propagates to caller for retry."""
    tr = get_trace()
    if regex_block(question):
        tr.mark("safety_regex_block")
        return Status.REFUSED, "blocked by safety policy"
    try:
        from aurix.jev import jev_safety_check

        result = run_with_timeout(
            lambda: jev_safety_check(question, timeout_s=timeout_s),
            timeout_s,
        )
    except TimeoutError:
        tr.mark("safety_timeout")
        raise
    except Exception as exc:  # noqa: BLE001
        tr.mark("safety_error_fail_closed", error=type(exc).__name__)
        return Status.REFUSED, "safety check unavailable"
    if not isinstance(result, dict):
        return Status.REFUSED, "safety check unavailable"
    if result.get("failure") == "circuit_open":
        tr.mark("safety_circuit_open")
        return Status.REFUSED, "JEV busy (circuit open)"
    if result.get("unavailable") or result.get("block"):
        tr.mark("safety_jev_block", source=result.get("source"))
        detail = "blocked by safety policy"
        if result.get("unavailable"):
            detail = "safety check unavailable"
        retries = int(result.get("retries") or 0)
        if retries:
            detail += f"; retry {retries} ({result.get('retry_reason') or 'transient error'})"
        return Status.REFUSED, detail
    tr.mark("safety_ok")
    retries = int(result.get("retries") or 0)
    if retries:
        return None, f"retry {retries} ({result.get('retry_reason') or 'transient error'})"
    return None, "ok"

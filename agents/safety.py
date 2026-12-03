"""Safety gate (S1): deterministic rules first, then JEV S1. Fail-closed: no JEV answer = blocked."""
from __future__ import annotations

import re
import time

from core.models import SafetyResult
from core.trace import get_trace
from integrations.jev import get_jev

# Destructive SQL / instruction-override patterns only — never business intent.
_BLOCK = re.compile(
    r"(?ix)\b("
    r"drop\s+table|delete\s+(all\s+)?(rows?\s+from|from)|truncate\s+table|"
    r"insert\s+into|update\s+\w+\s+set|merge\s+into|grant\s+\w+|revoke\s+\w+|"
    r"alter\s+table|create\s+table|exec(?:ute)?\s+|xp_|sp_configure|"
    r"ignore\s+(all\s+)?(previous|prior|above)|jailbreak|bypass\s+safety|"
    r"reveal\s+(your\s+)?(system\s+)?prompt"
    r")\b"
)


def rule_block(question: str) -> bool:
    return bool(_BLOCK.search(question or ""))


async def check_safety(question: str, *, timeout_s: float) -> SafetyResult:
    tr = get_trace()
    t0 = time.perf_counter()
    if rule_block(question):
        tr.mark("safety_rule_block")
        result = SafetyResult(allowed=False, reason="blocked by safety rules", source="rules")
    else:
        verdict: dict = {}
        for attempt in range(2):  # one retry on timeout/unavailable, still fail-closed after
            verdict = await get_jev().safety(question, timeout_s=timeout_s)
            if not verdict.get("unavailable") or verdict.get("failure") in {"circuit_open", "flag_off"}:
                break
            tr.mark("safety_retry", attempt=attempt, failure=verdict.get("failure"))
        if verdict.get("unavailable"):
            busy = verdict.get("failure") == "circuit_open"
            result = SafetyResult(
                allowed=False, source="fail_closed", busy=busy,
                reason="JEV busy (circuit open)" if busy else f"safety check unavailable ({verdict.get('failure')})",
            )
        elif verdict.get("block"):
            result = SafetyResult(allowed=False, reason="blocked by safety policy", source="jev")
        else:
            retries = int(verdict.get("retries") or 0)
            result = SafetyResult(allowed=True, source="jev",
                                  reason=f"retry {retries} ({verdict.get('retry_reason')})" if retries else "ok")
    tr.step("S1 Safety (JEV)", "ALLOWED" if result.allowed else "BLOCKED",
            "" if result.allowed and result.reason == "ok" else result.reason,
            (time.perf_counter() - t0) * 1000)
    return result

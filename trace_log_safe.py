"""Redact PII in operator logs sent to trace_stdout."""
from __future__ import annotations


def redact_for_trace(text: str) -> str:
    from data_profile import redact_pii_in_text

    redacted, _hits = redact_pii_in_text(str(text or ""))
    return redacted
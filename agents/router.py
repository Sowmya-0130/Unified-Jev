"""Query router (S4): JEV picks database / documents / both. Unavailable or low confidence -> BOTH,
which is the safe superset (both legs run, the answer uses whatever is grounded)."""
from __future__ import annotations

import time

from core.models import Route, RouteResult
from core.trace import get_trace
from integrations.jev import get_jev

SCHEMA_SUMMARY = "SQL tables and document indexes are available."


def map_choice(choice: str | None) -> Route | None:
    if not choice:
        return None
    c = choice.strip().lower()
    if c in {"sql", "database", "data", "structured", "sql-based"}:
        return "SQL"
    if c in {"docs", "documents", "document", "search", "unstructured", "semantic-based"}:
        return "DOCS"
    if "both" in c or "hybrid" in c:
        return "BOTH"
    if "doc" in c or "search" in c or "semantic" in c:
        return "DOCS"
    if "sql" in c or "database" in c or "table" in c:
        return "SQL"
    return None


async def route_question(question: str, *, timeout_s: float, low_confidence: float) -> RouteResult:
    tr = get_trace()
    t0 = time.perf_counter()
    result = await get_jev().route(question, SCHEMA_SUMMARY, timeout_s=timeout_s)
    choice = map_choice(result.get("choice"))
    conf = float(result.get("confidence") or 0.0)
    if result.get("failure") == "circuit_open":
        out = RouteResult(route="BOTH", source="fallback", note="JEV busy (circuit open)")
    elif choice is None:
        out = RouteResult(route="BOTH", source="fallback", note=f"unavailable ({result.get('failure')}) -> BOTH")
    elif conf < low_confidence:
        out = RouteResult(route="BOTH", confidence=conf, source="jev",
                          note=f"low confidence {conf:.2f} for {choice} -> BOTH")
    else:
        retries = int(result.get("retries") or 0)
        out = RouteResult(route=choice, confidence=conf, source="jev",
                          note=f"retry {retries} ({result.get('retry_reason')})" if retries else f"confidence {conf:.2f}")
    tr.step("S4 Route (JEV)", out.route, out.note, (time.perf_counter() - t0) * 1000)
    return out

"""S4 routing via JEV only — low confidence / error → BOTH."""
from __future__ import annotations

from typing import Literal

from aurix.executor import run_with_timeout
from aurix.trace import get_trace

Route = Literal["SQL", "DOCS", "BOTH"]


def _map_choice(choice: str | None) -> Route | None:
    if not choice:
        return None
    c = choice.strip().lower()
    if c in {"sql", "database", "data", "structured"}:
        return "SQL"
    if c in {"docs", "documents", "document", "search", "unstructured"}:
        return "DOCS"
    if c in {"both", "hybrid", "sql+docs", "sql_and_docs"}:
        return "BOTH"
    if "both" in c or "hybrid" in c:
        return "BOTH"
    if "doc" in c or "search" in c:
        return "DOCS"
    if "sql" in c or "database" in c or "table" in c:
        return "SQL"
    return None


def route_question(
    question: str,
    schema_summary: str = "",
    *,
    timeout_s: float = 3.0,
    low_confidence: float = 0.55,
) -> Route:
    tr = get_trace()

    def _once() -> dict:
        from aurix.jev import jev_routing_decision

        return jev_routing_decision(question, schema_summary, timeout_s=timeout_s)

    result: dict | None = None
    for attempt in range(2):
        try:
            result = run_with_timeout(_once, timeout_s)
            break
        except TimeoutError:
            tr.mark("route_timeout", attempt=attempt)
            result = None
        except Exception as exc:  # noqa: BLE001
            tr.mark("route_error", attempt=attempt, error=type(exc).__name__)
            result = None
    if not result:
        tr.mark("route_fallback_both")
        return "BOTH"
    choice = _map_choice(result.get("choice"))
    conf = float(result.get("confidence") or 0.0)
    retries = int(result.get("retries") or 0)
    if result.get("failure") == "circuit_open":
        tr.mark("jev_route_circuit_open")
    if retries:
        tr.mark(
            "jev_route_retry",
            retries=retries,
            reason=result.get("retry_reason") or "transient error",
        )
    if choice is None or conf < low_confidence:
        tr.mark("route_low_conf_both", choice=result.get("choice"), conf=conf)
        return "BOTH"
    tr.mark("route_ok", route=choice, conf=conf)
    return choice

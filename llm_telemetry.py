"""Hook AutoGen OpenAIWrapper for per-call ids and token usage (no secrets)."""
from __future__ import annotations

from typing import Any

_calls: list[dict[str, Any]] = []


def reset() -> None:
    _calls.clear()


def calls() -> list[dict[str, Any]]:
    return list(_calls)


def _usage_from_response(response: Any) -> dict[str, int]:
    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")
    if usage is None:
        return {}
    if hasattr(usage, "model_dump"):
        usage = usage.model_dump()
    elif not isinstance(usage, dict):
        try:
            usage = dict(usage)
        except Exception:  # noqa: BLE001
            return {}
    out: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens", "reasoning_tokens"):
        if key in usage and usage[key] is not None:
            try:
                out[key] = int(usage[key])
            except (TypeError, ValueError):
                pass
    details = usage.get("completion_tokens_details") or {}
    if "reasoning_tokens" in details and details["reasoning_tokens"] is not None:
        try:
            out["reasoning_tokens"] = int(details["reasoning_tokens"])
        except (TypeError, ValueError):
            pass
    return out


def estimate_cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate USD cost from AZURE_LLM_PRICE_PER_1K = [input_per_1k, output_per_1k]."""
    try:
        from API_unified import AZURE_LLM_PRICE_PER_1K

        prices = list(AZURE_LLM_PRICE_PER_1K or [0.0, 0.0])
    except Exception:  # noqa: BLE001
        prices = [0.0, 0.0]
    pin = float(prices[0]) if len(prices) > 0 else 0.0
    pout = float(prices[1]) if len(prices) > 1 else 0.0
    return (max(0, int(prompt_tokens)) / 1000.0) * pin + (
        max(0, int(completion_tokens)) / 1000.0
    ) * pout


def usage_summary_from_latency(latency: dict[str, Any] | None) -> dict[str, Any]:
    tok = (latency or {}).get("llm_tokens") or {}
    pt = int(tok.get("prompt_tokens") or 0)
    ct = int(tok.get("completion_tokens") or 0)
    cost = estimate_cost_usd(pt, ct)
    return {
        "prompt_tokens": pt,
        "completion_tokens": ct,
        "reasoning_tokens": int(tok.get("reasoning_tokens") or 0),
        "llm_api_calls": int(tok.get("llm_api_calls") or 0),
        "est_cost_usd": round(cost, 6),
    }


def attach_usage_to_response(response: dict[str, Any], trace: dict[str, Any] | None) -> dict[str, Any]:
    """Copy token/cost summary onto the user-facing response for the UI expander."""
    lat = (trace or {}).get("latency") if isinstance(trace, dict) else None
    summary = usage_summary_from_latency(lat if isinstance(lat, dict) else None)
    response["llm_usage"] = summary
    if isinstance(lat, dict):
        lat["est_cost_usd"] = summary["est_cost_usd"]
    return response


def _response_id(response: Any) -> str | None:
    rid = getattr(response, "id", None)
    if rid:
        return str(rid)
    if isinstance(response, dict):
        return response.get("id")
    return None


def _agent_name(config: dict) -> str:
    agent = config.get("agent")
    return getattr(agent, "name", None) or str(agent or "unknown")


def install() -> None:
    from autogen.oai.client import OpenAIWrapper

    if getattr(OpenAIWrapper, "_aurix_telemetry_installed", False):
        return

    original = OpenAIWrapper.create

    def create(self, **config: Any):  # type: ignore[no-untyped-def]
        from jev_trace import record_llm_api_call

        response = original(self, **config)
        usage = _usage_from_response(response)
        rid = _response_id(response)
        cached = bool(getattr(response, "is_cached", 0) if hasattr(response, "is_cached") else False)
        agent = _agent_name(config)
        row = {
            "response_id": rid,
            "agent": agent,
            "cached": cached,
            **usage,
        }
        _calls.append(row)
        record_llm_api_call(agent, response_id=rid, usage=usage, cached=cached)
        # Per-call cost line (aggregated request cost is logged in latency summary).
        try:
            from jev_trace import trace_stdout

            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            if pt or ct:
                cost = estimate_cost_usd(pt, ct)
                trace_stdout(
                    f"LLM usage [{agent}]: prompt={pt} completion={ct} "
                    f"est_cost=${cost:.6f}"
                )
        except Exception:  # noqa: BLE001
            pass
        return response

    OpenAIWrapper.create = create  # type: ignore[method-assign]
    OpenAIWrapper._aurix_telemetry_installed = True
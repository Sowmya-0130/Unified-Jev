"""Build get_final_answer response dict from pipeline transcript."""
from __future__ import annotations

import json
from typing import Any


def _parse_json_content(raw: str) -> dict:
    text = str(raw or "").replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {}


def build_response(base: dict, ctx_transcript: list[dict], *, analysis_type: str) -> dict:
    response = dict(base)
    response["analysis_type"] = analysis_type or response.get("analysis_type", "")
    for item in ctx_transcript:
        name = item.get("name")
        content = item.get("content", "")
        if name == "jev_s4_routing":
            parsed = _parse_json_content(content)
            response["analysis_type"] = parsed.get("analysis_type") or response["analysis_type"]
            response["Reasoning"] = parsed.get("Reasoning") or parsed.get("next_step") or response.get("Reasoning", "")
        if name == "Sql_Generator":
            parsed = _parse_json_content(content)
            # Prefer the latest generator SQL (repair overwrites the first draft).
            if parsed.get("sql_query"):
                response["query"] = parsed.get("sql_query")
                response["generated_sql"] = parsed.get("sql_query")
            response["query_explanation"] = parsed.get("sql_question") or response.get(
                "query_explanation", ""
            )
        if name == "Sql_tool":
            response["DB_table"] = content
        if name == "Insight_Generator":
            parsed = _parse_json_content(content)
            response["query_answer"] = parsed.get("query_answer") or response.get("query_answer")
            if parsed.get("executed_sql") or parsed.get("query") or parsed.get("sql_query"):
                response["query"] = (
                    parsed.get("executed_sql")
                    or parsed.get("query")
                    or parsed.get("sql_query")
                )
            response["database_name"] = parsed.get("db_name") or response.get("database_name")
        if name == "llm_answer_maker":
            response["llm_answer"] = content if isinstance(content, str) else str(content)

    try:
        from jev_trace import get_executed_sqls

        executed = get_executed_sqls() or []
        if executed:
            response["query"] = executed[-1]
            response["generated_sql"] = response.get("generated_sql") or executed[-1]
    except Exception:  # noqa: BLE001
        pass
    if response.get("query") and not response.get("generated_sql"):
        response["generated_sql"] = response.get("query")

    response["final_answer"] = {
        "query_answer": response.get("query_answer") or "",
        "llm_answer": response.get("llm_answer") or "",
    }
    from response_ui import response_type_for_analysis

    response["response_type"] = response_type_for_analysis(
        response.get("analysis_type") or analysis_type,
        partial_docs_pending=bool(response.get("docs_pending")),
    )
    return response
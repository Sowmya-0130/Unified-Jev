"""Context builder + Sql_Generator (+ one repair)."""
from __future__ import annotations

import json
from typing import Any

from aurix.config import Settings
from aurix.knowledge import Knowledge, strip_guess
from aurix.llm import chat_json
from aurix.sql_validate import validate_sql
from aurix.trace import get_trace

_SQL_SYSTEM = """You are a senior analytics engineer writing one Microsoft SQL Server SELECT.
Return JSON only:
{
  "needs_clarification": false,
  "clarifying_question": "",
  "options": [],
  "sql": "SELECT ...",
  "plan": {
    "tables": [],
    "measure": "",
    "aggregate": "",
    "group_by": [],
    "filters": [],
    "time_window": "",
    "order": "",
    "limit": 25,
    "answer_label": "short label for the metric including unit if known"
  }
}
Rules (generic):
- Use ONLY tables/columns given in context. If the measure is missing → needs_clarification=true.
- AVG/ratios: CAST(... AS decimal(18,4)) first. Text-stored numbers: TRY_CAST and note dropped rows in plan.filters.
- Text-stored dates: TRY_CAST(... AS date) before filtering.
- Exact IDs/codes from the question: match exactly, never fuzzy.
- Always TOP N for lists (N from context). Never SELECT *.
- Single SELECT or WITH…SELECT only. No writes.
"""


def generate_sql(
    kb: Knowledge,
    question: str,
    dataset_id: str,
    *,
    settings: Settings | None = None,
    repair_error: str | None = None,
    prior_sql: str | None = None,
) -> dict[str, Any]:
    settings = settings or kb.settings
    cards = kb.cards_for_dataset(dataset_id, question, settings.table_card_k)
    currency = kb.currency_for(dataset_id)
    payload = {
        "question": question,
        "dataset_id": dataset_id,
        "top_n": settings.top_n,
        "currency_from_catalog": currency,
        "table_cards": cards,
        "repair_error": repair_error,
        "prior_sql": prior_sql,
    }
    agent = "Sql_Generator_repair" if repair_error else "Sql_Generator"
    data = chat_json(
        _SQL_SYSTEM,
        json.dumps(payload, ensure_ascii=False),
        agent=agent,
        timeout_s=settings.llm_timeout_s,
    )
    if data.get("needs_clarification"):
        return data
    sql = str(data.get("sql") or "").strip()
    if not sql:
        data["needs_clarification"] = True
        return data
    vr = validate_sql(sql, kb, dataset_id)
    data["_validate"] = {"ok": vr.ok, "message": vr.message, "error_class": vr.error_class}
    if not vr.ok:
        data["_invalid"] = True
    # scrub guess text from plan label
    plan = data.get("plan") if isinstance(data.get("plan"), dict) else {}
    if plan.get("answer_label"):
        plan["answer_label"] = strip_guess(str(plan["answer_label"]))
        data["plan"] = plan
    get_trace().mark("sql_generated", ok=vr.ok, dataset=dataset_id)
    return data

"""Sql_Generator: context builder + one LLM call (with verified few-shot examples) + validation."""
from __future__ import annotations

import json
import re
from typing import Any

from core.config import Settings
from agents.schema_linker import counts_entity, entity_tables, preferred_measures
from integrations.knowledge import Knowledge, strip_guess
from integrations.llm import chat_json
from agents.sql_examples import examples_for
from agents.sql_validator import ValidateResult, validate_sql
from core.trace import get_trace

_SQL_SYSTEM = """You are a senior analytics engineer writing one Microsoft SQL Server SELECT.
Return JSON only:
{
  "needs_clarification": false,
  "cannot_answer_from_tables": false,
  "clarifying_question": "",
  "options": [],
  "sql": "SELECT ...",
  "docs_subquestion": "part of the user question that tables cannot answer; empty string if none",
  "plan": {
    "tables": [],
    "measure": "",
    "aggregate": "",
    "group_by": [],
    "filters": [],
    "time_window": "",
    "order": "",
    "limit": null,
    "answer_label": "short metric label; omit currency/unit unless currency_from_catalog is set"
  }
}
Rules (generic):
- Use ONLY tables/columns in context. Prefer role=fact over role=sample/sim for dataset-wide totals.
- preferred_measures: when present, USE those table_column values unless the question names another column.
- Counting entities: COUNT(*) on the table in entity_tables when given.
- A request for an entity distribution/split by a dimension uses COUNT(*) per group unless the
  question explicitly asks for a numeric measure; do not substitute a measure sum for row counts.
- Quantities/amounts: SUM/AVG the measure column (preferred_measures when given).
- Simplest query: ONE table unless the question clearly needs another. If a column in one table already
  answers the question (a label column for the requested grouping already exists), do NOT join.
- JOIN only with an exact column pair listed in allowed_joins ("a.x = b.y"); never join columns of
  different types (number vs text); never join on weak_links_do_not_join.
- Filters ONLY for literals retained in filter_question and supported by value_hits (exact → = stored value; partial → LIKE).
  Never turn dataset-selection wording removed from filter_question into a row filter.
  Dataset/brand names that selected the dataset are NOT filters. IDs/codes match exactly as strings.
- ID / code columns: compare as strings (e.g. Order_ID = 'O1000'). Never CAST/CONVERT/TRY_CAST an ID column
  when comparing to an ID token from the question.
- Do NOT invent joins or filters. The grand_total required by the breakdown rule below is the only
  added aggregate allowed.
- TOP N / ORDER BY only when the question asks for top/most/highest/lowest N, except for the bounded
  display limit explicitly allowed by the breakdown rule below. "by X" group-bys return all groups (cap list_cap).
- When grouping by a non-unique name, group by the entity key (ID) and also select the name.
- For an unfiltered request for the total/sum of a measure, when table_cards identify a descriptive
  entity/category column alongside the measure, return a measure breakdown by that label plus the
  true grand total. Choose both columns from the selected table's schema and metadata; do not guess
  names. Prefer the most specific entity/item name over a broader category when both are available,
  unless the question asks for a category-level breakdown. Use SELECT TOP 25 <label>, SUM(<measure>) AS <metric>,
  SUM(SUM(<measure>)) OVER () AS grand_total ... GROUP BY <label> ORDER BY <metric> DESC.
  The TOP 25 limits displayed groups only; grand_total must include every group.
- Do not add this breakdown for a single-ID or otherwise filtered total, a simple entity row count,
  or when the question already requests a grouping or TOP N; honor the requested query shape instead.
- AVG/rates: CAST(... AS decimal(18,4)). Text numbers (non-ID): TRY_CAST. Text dates: TRY_CAST AS date; months use half-open [start, next).
- examples (when present) are verified queries for this dataset: reuse their table/column/shape choices,
  never their filter values unless the question states them.
- Never SELECT *. No writes. If tables cannot answer (policy/docs text) set cannot_answer_from_tables=true and sql="".
- docs_subquestion: extract the document/policy part of a hybrid question; "" when SQL alone covers it.
- answer_label: never invent USD/INR; only include a unit if currency_from_catalog is set.
- cannot_answer_from_tables is decided only by you (the generator); do not invent columns.
- Percentages are 0-100: 100.0 * part / total, CAST to decimal(18,2). Never return fractions.
- Intent priority: for an entity/row distribution across a dimension, count rows per requested group
  unless the question explicitly names a measure to sum, average, or express as a percentage. Do not
  infer a measure sum from preferred_measures alone. Apply the automatic grand-total breakdown only
  to explicit total/sum requests that do not already ask for a grouping or TOP N.
"""


def generate_sql(
    kb: Knowledge,
    question: str,
    dataset_id: str,
    *,
    settings: Settings | None = None,
    repair_error: str | None = None,
    prior_sql: str | None = None,
    force: bool = False,
    filter_question: str | None = None,
) -> dict[str, Any]:
    settings = settings or kb.settings
    tr = get_trace()
    tr.stage_begin("context")
    fq = filter_question or question
    value_hits = kb.value_resolve(fq, dataset_id)
    prefs = preferred_measures(kb, question, dataset_id)
    ents = entity_tables(kb, question, dataset_id)
    cards = kb.cards_for_dataset(
        dataset_id,
        question,
        settings.table_card_k,
        pinned=ents
        + [
            ".".join(str(p["table_column"]).split(".")[:2])
            for p in prefs
            if p.get("table_column")
        ],
    )
    currency = kb.currency_for(dataset_id)
    join_keys = kb.allowed_join_keys(dataset_id)
    joins = [
        f"{k['left']}.{k['left_col']} = {k['right']}.{k['right_col']}"
        for k in join_keys
        if k.get("ok")
    ]
    weak_links = [
        f"{k['left']}.{k['left_col']} ~ {k['right']}.{k['right_col']} "
        f"({k['pct']:g}% match) - do NOT join on this; use the column directly"
        for k in join_keys
        if not k.get("ok") and k.get("pct") is not None
    ]
    payload = {
        "question": fq,
        "filter_question": fq,
        "dataset_id": dataset_id,
        "list_cap": settings.list_cap,
        "ranked_top_n": settings.ranked_top_n,
        "currency_from_catalog": currency,
        "table_cards": cards,
        "allowed_joins": joins[:40],
        "weak_links_do_not_join": weak_links[:10],
        "value_hits": value_hits[:12],
        "preferred_measures": prefs,
        "entity_tables": ents,
        "repair_error": repair_error,
        "prior_sql": prior_sql,
        "force_sql": force,
        "prefer_fact_tables": True,
        "examples": examples_for(kb, fq, dataset_id),
        "instruction": (
            "Dataset is selected — write SQL using ONLY listed columns. Do not clarify. "
            "Use entity_tables for COUNT(*). Use preferred_measures for SUM/AVG. "
            "For a row/entity distribution by dimension, use COUNT(*) per group unless the question "
            "explicitly names a measure; do not infer a sum from preferred_measures. "
            "For an unfiltered total/sum with a descriptive column in table_cards, group by that "
            "metadata-defined label and include SUM(SUM(measure)) OVER() AS grand_total. "
            "Do not add this breakdown for filtered totals, simple counts, or explicit grouping/TOP N. "
            "Filters only from filter_question/value_hits. "
            "Compare ID columns as strings (no CAST). Fill docs_subquestion for any non-SQL part."
        ),
    }
    tr.stage_end("context")
    tr.stage_begin("llm")
    agent = "Sql_Generator_repair" if repair_error else "Sql_Generator"
    data = chat_json(
        _SQL_SYSTEM,
        json.dumps(payload, ensure_ascii=False),
        agent=agent,
        timeout_s=settings.llm_timeout_s,
        reasoning_effort="minimal",
    )
    tr.stage_end("llm")
    if data.get("cannot_answer_from_tables"):
        data["sql"] = ""
        return data
    if data.get("needs_clarification") and not force:
        return data
    if data.get("needs_clarification") and force:
        data["needs_clarification"] = False
    sql = str(data.get("sql") or "").strip()
    if (
        len(ents) == 1
        and re.search(r"\bCOUNT\s*\(\s*\*\s*\)", sql, re.I)
        and not re.search(r"\b(?:GROUP\s+BY|JOIN|WHERE)\b", sql, re.I)
    ):
        schema, table = ents[0].split(".", 1)
        sql = f"SELECT COUNT(*) AS n FROM [{schema}].[{table}]"
        plan = data.get("plan") if isinstance(data.get("plan"), dict) else {}
        plan["tables"] = [ents[0]]
        plan["aggregate"] = "count"
        data["plan"] = plan
        data["sql"] = sql
    if not sql:
        if force:
            data["_invalid"] = True
            data["_validate"] = {"ok": False, "message": "empty sql", "error_class": "empty"}
            return data
        data["needs_clarification"] = True
        return data
    vr = validate_sql(sql, kb, dataset_id, question=fq, value_hits=value_hits)
    counted = counts_entity(question, ents, prefs)
    if vr.ok and counted and not re.search(r"\bCOUNT\s*\(", sql, re.I):
        vr = ValidateResult(
            False,
            f"the question counts rows of {counted}: use COUNT(*) FROM {counted} (GROUP BY the requested column "
            "of that table); do not SUM or AVG a measure and do not join another table for the label",
            "intent",
        )
    data["_validate"] = {"ok": vr.ok, "message": vr.message, "error_class": vr.error_class,
                         "absent": list(vr.absent), "kept": list(vr.kept)}
    data["_value_hits"] = value_hits
    if not vr.ok:
        data["_invalid"] = True
        col_lists = {}
        for t in kb.tables_for_dataset(dataset_id)[:12]:
            key = f"{t['schema']}.{t['name']}"
            col_lists[key] = kb.columns_for_table(t["schema"], t["name"])
        data["_column_lists"] = col_lists
    plan = data.get("plan") if isinstance(data.get("plan"), dict) else {}
    if plan.get("answer_label"):
        label = strip_guess(str(plan["answer_label"]))
        if not currency:
            for tok in ("USD", "INR", "EUR", "GBP", "currency unknown", "unknown currency"):
                label = label.replace(tok, "").replace(tok.lower(), "")
            label = " ".join(label.split()).strip(" :-")
        plan["answer_label"] = label
        data["plan"] = plan
    data["docs_subquestion"] = str(data.get("docs_subquestion") or "").strip()
    get_trace().mark("sql_generated", ok=vr.ok, dataset=dataset_id)
    return data
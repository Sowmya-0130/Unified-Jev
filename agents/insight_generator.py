"""Insight_Generator: the database answer.

1. Deterministic answer from rows (table / scalar / headline) — grounded by construction, shown first.
2. Zero rows -> parameterised template naming the filters and the time window that matched nothing.
3. Optional streamed insight (2-3 sentences, itemised before totals). Every number it writes must
   exist in the result; otherwise it is regenerated once (non-streamed), then dropped (template only).
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, AsyncIterator

from agents.answer_format import _nums_in, _result_numbers, build_answer, format_direct
from core.status import Status
from core.trace import get_trace
from integrations.llm import astream_text, chat_json

_INSIGHT_SYSTEM = (
    "You write a short business insight about a database query result for a non-technical reader. "
    "Rules: 2-3 sentences, plain prose, no headings, no tables. Mention the most important item(s) first, "
    "itemise the top contributors before stating any total. Use ONLY numbers that appear in answer_text "
    "or rows, copied exactly as written (same digits, commas and decimals). Never compute new numbers, "
    "percentages, differences or averages. Never mention a currency unless answer_text shows one. "
    "If the result is a single number, restate it in one sentence."
)


def no_rows_message(plan: dict[str, Any] | None, dataset_label: str | None) -> str:
    plan = plan or {}
    filters = [str(f) for f in (plan.get("filters") or []) if str(f).strip()]
    window = str(plan.get("time_window") or "").strip()
    parts = []
    if filters:
        parts.append("filter " + "; ".join(filters))
    if window:
        parts.append(f"time window {window}")
    where = f" in **{dataset_label}**" if dataset_label else ""
    if parts:
        return (f"No matching rows{where} for {' and '.join(parts)}. "
                "Try a wider date range or a different value.")
    return f"No matching rows{where}."


def deterministic_answer(rows: list[dict[str, Any]], plan: dict[str, Any] | None, question: str, *,
                         sql: str, known_unit: str | None, settings: Any,
                         dataset_label: str | None) -> tuple[Status, str]:
    status, text = build_answer(
        rows, plan, question, sql=sql, allow_insight=False, llm_timeout_s=settings.llm_timeout_s,
        known_unit=known_unit, ranked_top_n=settings.ranked_top_n, list_cap=settings.list_cap,
    )
    if status is Status.NO_ROWS:
        text = no_rows_message(plan, dataset_label)
    elif status is Status.OK and len(rows) == 1:
        direct = format_direct(rows, plan, known_unit=known_unit, question=question)
        shown = " ".join(re.findall(r"\*\*(.+?)\*\*", direct))  # the values; labels may hold years etc.
        if direct and shown and set(_nums_in(shown)) <= set(_nums_in(text)) | _result_numbers(rows):
            text = direct  # direct answer first; same numbers as the grounded template
    return status, text


def source_line(sql: str, dataset_label: str | None) -> str:
    """'Source: `dbo.orders` (Demo orders)' — the tables the answer was read from."""
    try:
        import sqlglot
        from sqlglot import exp

        tree = sqlglot.parse_one(sql or "", read="tsql")
        ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
        names = []
        for t in tree.find_all(exp.Table):
            if not t.name or t.name.lower() in ctes:
                continue
            full = f"{t.db}.{t.name}" if t.db else t.name
            if full not in names:
                names.append(full)
    except Exception:  # noqa: BLE001
        return ""
    if not names:
        return ""
    tables = ", ".join(f"`{n}`" for n in names[:4])
    return f"Source: {tables}" + (f" ({dataset_label})" if dataset_label else "")


def insight_grounded(insight: str, rows: list[dict[str, Any]], answer_text: str) -> bool:
    """Every number in the insight must appear in the rows, the shown answer, or be the row count."""
    allowed = set(_result_numbers(rows)) | set(_nums_in(answer_text)) | {float(len(rows))}
    for n in _nums_in(insight):
        if not any(abs(n - a) <= 0.01 for a in allowed):
            return False
    return True


def _payload(question: str, rows: list[dict[str, Any]], answer_text: str) -> str:
    return json.dumps({"question": question, "answer_text": answer_text[:3000], "rows": rows[:30]},
                      ensure_ascii=False, default=str)


async def stream_insight(question: str, rows: list[dict[str, Any]], answer_text: str, *,
                         timeout_s: float) -> AsyncIterator[tuple[str, str]]:
    """Yield ("token", delta) while streaming, then ("final", text) or ("replace", text)/("drop", "")."""
    tr = get_trace()
    t0 = time.perf_counter()
    draft = ""
    try:
        async for delta in astream_text(_INSIGHT_SYSTEM, _payload(question, rows, answer_text),
                                        agent="Insight_Generator", timeout_s=timeout_s, max_tokens=400):
            draft += delta
            yield "token", delta
    except Exception as exc:  # noqa: BLE001 - insight is optional; the table already answered
        tr.step("Insight_Generator (LLM)", "skipped", type(exc).__name__, (time.perf_counter() - t0) * 1000)
        yield "drop", ""
        return
    draft = draft.strip()
    if draft and insight_grounded(draft, rows, answer_text):
        tr.step("Insight_Generator (LLM)", "GROUNDED", "numbers match the result", (time.perf_counter() - t0) * 1000)
        yield "final", draft
        return
    tr.step("Insight_Generator (LLM)", "NOT GROUNDED", "regenerating once", (time.perf_counter() - t0) * 1000)
    t1 = time.perf_counter()
    try:
        import asyncio

        data = await asyncio.to_thread(
            chat_json,
            _INSIGHT_SYSTEM + ' Return JSON {"insight": "..."}. Your previous draft used a number not in the '
            "result; use only numbers copied from answer_text.",
            _payload(question, rows, answer_text), agent="Insight_Generator_regen",
            timeout_s=timeout_s, max_tokens=400, reasoning_effort="minimal",
        )
        retry = str(data.get("insight") or "").strip()
    except Exception:  # noqa: BLE001
        retry = ""
    if retry and insight_grounded(retry, rows, answer_text):
        tr.step("Insight regenerate", "GROUNDED", "", (time.perf_counter() - t1) * 1000)
        yield "replace", retry
        return
    tr.step("Insight regenerate", "DROPPED", "template answer only", (time.perf_counter() - t1) * 1000)
    yield "drop", ""
"""Insight_Generator prompt (structured output + grounding)."""
from __future__ import annotations

import re

INSIGHT_BASE = """
You are a helpful AI assistant (like ChatGPT / Claude).
You receive ONLY: question, executed_sql, and SQL result JSON.
Return strict JSON with exactly these keys:
- query_answer (string, user-visible; numbers MUST come from the result)
- inference (short string)
- executed_sql (must equal the SQL that was actually run)
- python_code (null unless chart explicitly needed)

No other keys. No invented numbers or columns.

Write a natural, conversational reply in query_answer:
- Lead with the answer in full sentences.
- Bold key names and numbers with **...**.
- Money/amounts: present clearly (e.g. **$17,203.80** or **17,203.8**).
- Averages/ratings: round to **2 decimal places** (e.g. **3.93**, never 3.9333333333).
- Multi-row: short intro + numbered lines; use the values, not raw field labels.
- Keep every asked dimension (names, categories, departments) next to its metric.
- Do NOT print labels like "Order Id:", "Product_Name:", "Total_Amount:",
  or "field Total_Employees = …".
- Do NOT say "fresh database lookup", "query_answer", "The answer is",
  or "Based on the database".
- Do NOT echo the user question as a markdown header.
- Speak naturally: "We have **100** employees." not "Total_Employees = 100".
- Include ONLY fields the user asked for; never drop a requested field.
- If the DB returned N rows in the preview, cover those N rows; if told the
  preview is truncated, say you are showing the first N of M and cover those N.
- Empty result: politely say you couldn't find a match and suggest a rephrase.
- If a clarified question is provided, the UI may show "Did you mean…?" above
  your answer — still write the answer using the clarified entity spellings.
  Do NOT invent a Did-you-mean line yourself unless instructed.

Cycle 89 — no SQL-like formula lines in the hero answer:
- Do NOT append AVG(...)/SUM(...)/COUNT(...), "filtered to …", "How:",
  "Explanation:", or "Formula:" lines after the answer.
- Keep the answer as clean natural prose only. Raw SQL belongs only in the
  Query & Explanation panel (handled by the UI), never in query_answer.
"""


_NARRATIVE_INTENT = re.compile(
    r"\b(why|explain|summarize|summarise|describe|interpret|break\s+down|walk\s+me\s+through)\b",
    re.I,
)


def question_wants_llm_insight(question: str) -> bool:
    """True when the user asks for narrative insight beyond raw DB formatting."""
    return bool(_NARRATIVE_INTENT.search(question or ""))


def should_use_insight_llm(question: str) -> bool:
    """
    Cycle 70: template-first for simple SQL.
    Insight LLM only for narrative asks (why/explain/…) or when
    INSIGHT_LLM_PREFERRED=true (explicit force).
    """
    if question_wants_llm_insight(question):
        return True
    try:
        from API_unified import INSIGHT_LLM_PREFERRED

        return bool(INSIGHT_LLM_PREFERRED)
    except Exception:  # noqa: BLE001
        return False


_SIMPLE_AGG_INTENT = re.compile(
    r"\b(how\s+many|number\s+of|count|total|sum|average|avg|mean)\b",
    re.I,
)


def question_is_simple_aggregate(question: str) -> bool:
    """Scalar COUNT/SUM/AVG-style asks — prefer deterministic template Insight."""
    q = (question or "").strip()
    if not q or question_wants_llm_insight(q):
        return False
    if not _SIMPLE_AGG_INTENT.search(q):
        return False
    # Exclude top-N / list / breakdown — those still want richer Insight when preferred.
    try:
        from question_shape import detect_question_shape, shape_wants_multi_row

        if shape_wants_multi_row(detect_question_shape(q)):
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


def prefer_template_insight_first(question: str) -> bool:
    """
    True when we should try answer_template before any Insight LLM call.

    Cycle 90: simple aggregate questions always template-first (saves 5–8s),
    even when INSIGHT_LLM_PREFERRED=true. Narrative asks still force LLM.
    """
    if question_wants_llm_insight(question):
        return False
    if question_is_simple_aggregate(question):
        return True
    try:
        from API_unified import INSIGHT_LLM_PREFERRED

        if bool(INSIGHT_LLM_PREFERRED):
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


def build_insight_system_message(
    *,
    question: str,
    executed_sql: str,
    result_preview: str,
    clarified_question: str = "",
    entity_corrections: list[tuple[str, str]] | None = None,
    preview_truncated: bool = False,
    preview_shown: int = 0,
    preview_total: int = 0,
) -> str:
    preview = (result_preview or "")[:4000]
    clar = (clarified_question or "").strip()
    corr = entity_corrections or []
    clarify_block = ""
    if corr:
        pairs = ", ".join(f"'{a}'→'{b}'" for a, b in corr)
        clarify_block = (
            f"Entity spelling corrections (catalog-matched, case/typo): {pairs}\n"
            f"Clarified question: {clar or question}\n"
            "Use the corrected spellings in your answer prose.\n"
        )
    trunc_block = ""
    if preview_truncated and preview_total > preview_shown > 0:
        trunc_block = (
            f"Preview is truncated: showing first {preview_shown} of "
            f"{preview_total} rows. Cover these {preview_shown} rows and "
            f"mention you are showing the first {preview_shown} of {preview_total}.\n"
        )
    return (
        INSIGHT_BASE
        + "\n**This request**\n"
        + f"User asked: {question}\n"
        + clarify_block
        + trunc_block
        + f"Database returned these rows (JSON): {preview}\n"
        + f"Executed SQL (for grounding only — do not dump it to the user): {executed_sql}\n"
        + "Instruction: answer in natural chat prose; include every field the user "
        "asked for; do not invent values; bold the important figures; "
        "round averages/ratings to 2 decimals; do NOT append AVG/SUM/COUNT "
        "formula lines or full SQL to query_answer.\n"
    )

"""Case/typo clarification: Did you mean…? (catalog-driven, no hardcoding)."""
from __future__ import annotations

import re
from typing import Any


def entity_corrections(
    originals: list[str],
    resolved: list[str],
) -> list[tuple[str, str]]:
    """Pairs where user text differs from catalog spelling (case or typo)."""
    out: list[tuple[str, str]] = []
    for a, b in zip(originals or [], resolved or []):
        aa, bb = str(a or "").strip(), str(b or "").strip()
        if not aa or not bb:
            continue
        if aa != bb:
            out.append((aa, bb))
    return out


def rewrite_question_with_corrections(
    question: str,
    corrections: list[tuple[str, str]],
) -> str:
    """Replace user entity tokens with catalog-canonical spelling."""
    out = question or ""
    # Longer originals first so multi-word entities win.
    ordered = sorted(corrections, key=lambda p: len(p[0]), reverse=True)
    for orig, canon in ordered:
        if not orig or not canon:
            continue
        out = re.sub(
            rf"(?i)\b{re.escape(orig)}\b",
            canon,
            out,
            count=1,
        )
    return out.strip()


def rewrite_sql_literals_with_corrections(
    sql: str,
    corrections: list[tuple[str, str]],
) -> str:
    """
    Rewrite N'…' / '…' string literals from user spelling → catalog Sample spelling.
    One-shot empty-result repair; no domain hardcoding.
    """
    out = sql or ""
    if not out or not corrections:
        return out
    ordered = sorted(corrections, key=lambda p: len(p[0]), reverse=True)
    for orig, canon in ordered:
        o = str(orig or "").strip()
        c = str(canon or "").strip()
        if not o or not c or o == c:
            continue
        # Unicode and ASCII string literals (SQL Server N'…').
        for quote in ("N'", "'"):
            pattern = re.compile(
                re.escape(quote + o.replace("'", "''")) + "'",
                re.IGNORECASE,
            )
            repl = quote + c.replace("'", "''") + "'"
            out = pattern.sub(repl, out)
    return out


def corrections_from_samples(
    entities: list[str],
    samples_map: dict[str, dict[str, list[str]]] | None,
) -> list[tuple[str, str]]:
    """Build (user, canonical) pairs via fuzzy Sample match when available."""
    from schema_grounding import fuzzy_match_sample

    all_vals: list[str] = []
    for cols in (samples_map or {}).values():
        for vals in (cols or {}).values():
            all_vals.extend(vals or [])
    if not all_vals:
        return []
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for e in entities or []:
        s = str(e or "").strip()
        if not s or s.lower() in seen:
            continue
        matched = fuzzy_match_sample(s, all_vals)
        if matched and matched != s:
            out.append((s, matched))
            seen.add(s.lower())
    return out


# Catalog-agnostic synonym families — only used when Samples contain the target.
_FILTER_SYNONYM_FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"yes", "true", "y", "1", "actionable"}),
    frozenset({"no", "false", "n", "0"}),
    frozenset({"high", "hi", "urgent"}),
    frozenset({"medium", "med", "mid"}),
    frozenset({"low", "lo"}),
)


def corrections_from_sql_literals(
    sql: str,
    samples_map: dict[str, dict[str, list[str]]] | None,
) -> list[tuple[str, str]]:
    """
    Cycle 77: map N'…' filter literals onto live Samples (incl. yes→1 when Samples
    expose 0/1). No table/brand hardcoding — families only apply if Sample exists.
    """
    from schema_grounding import fuzzy_match_sample

    all_vals: list[str] = []
    for cols in (samples_map or {}).values():
        for vals in (cols or {}).values():
            all_vals.extend(str(v).strip() for v in (vals or []) if str(v).strip())
    if not all_vals:
        return []
    pool_l = {v.lower(): v for v in all_vals}
    literals = re.findall(r"(?i)N?'([^']+)'", sql or "")
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for lit in literals:
        s = str(lit or "").strip()
        if not s or s.lower() in seen:
            continue
        matched = fuzzy_match_sample(s, all_vals)
        if matched and matched != s:
            out.append((s, matched))
            seen.add(s.lower())
            continue
        key = s.lower()
        for fam in _FILTER_SYNONYM_FAMILIES:
            if key not in fam:
                continue
            for cand in fam:
                if cand in pool_l and pool_l[cand] != s:
                    out.append((s, pool_l[cand]))
                    seen.add(s.lower())
                    break
            break
    return out


def soft_plural_literal_corrections(
    sql: str,
    samples_map: dict[str, dict[str, list[str]]] | None = None,
) -> list[tuple[str, str]]:
    """
    Cycle 82/83: fold multi-word N'…' literals via English plural stems
    (Notices→Notice) ONLY when Samples contain the singular (fuzzy).
    Blind plural without Samples caused Gloves→Glove on wrong tables.
    Phrase-only (≥2 tokens). No table/brand hardcoding.
    """
    from schema_grounding import _soft_plural_stems, fuzzy_match_sample

    all_vals: list[str] = []
    for cols in (samples_map or {}).values():
        for vals in (cols or {}).values():
            all_vals.extend(str(v).strip() for v in (vals or []) if str(v).strip())
    if not all_vals:
        return []

    literals = re.findall(r"(?i)N?'([^']+)'", sql or "")
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for lit in literals:
        s = str(lit or "").strip()
        if not s or s.lower() in seen:
            continue
        parts = s.split()
        if len(parts) < 2:
            continue
        last = parts[-1]
        stems = _soft_plural_stems(last)
        singular = None
        for st in stems:
            if st == last.lower():
                continue
            # Prefer drop-trailing-s / ies→y style singular.
            if last.lower().endswith("s") and not last.lower().endswith("ss"):
                if len(st) < len(last):
                    singular = st
                    break
        if not singular:
            continue
        if last.isupper():
            fixed_last = singular.upper()
        elif last[:1].isupper():
            fixed_last = singular[:1].upper() + singular[1:]
        else:
            fixed_last = singular
        new_lit = " ".join(parts[:-1] + [fixed_last])
        if new_lit == s:
            continue
        # Require Samples evidence (exact or fuzzy near-match).
        matched = fuzzy_match_sample(new_lit, all_vals) or fuzzy_match_sample(
            s, all_vals
        )
        if not matched or matched.lower() == s.lower():
            # Accept only if matched differs from plural source (singular hit).
            continue
        out.append((s, matched))
        seen.add(s.lower())
    return out


def format_did_you_mean(clarified_question: str) -> str:
    q = (clarified_question or "").strip()
    if not q:
        return ""
    return f"_Did you mean: **{q}**?_\n\n"


def prepend_did_you_mean(answer: str, clarified_question: str) -> str:
    """Put clarification above the answer (ChatGPT-style)."""
    body = (answer or "").strip()
    head = format_did_you_mean(clarified_question)
    if not head:
        return body
    if body.lower().startswith("did you mean") or "_did you mean:" in body.lower():
        return body
    return f"{head}{body}" if body else head.strip()


_FAIL_ANSWER_MARKERS = (
    "couldn't pin down exact numbers",
    "could not pin down exact numbers",
    "rephrase or add a bit more detail",
    "could not find enough information",
    "no matching rows",
    "entity not found",
    "i couldn't find",
)


def _answer_looks_like_failure(text: str) -> bool:
    """Cycle 84: skip Did-you-mean on honest/exit stubs (SQL-only and Combined)."""
    t = (text or "").strip().lower()
    if not t:
        return True
    return any(m in t for m in _FAIL_ANSWER_MARKERS)


def apply_clarification_to_response(resp: dict[str, Any], ctx: Any) -> dict[str, Any]:
    """
    If entities were case/typo-corrected, prepend Did you mean… to query_answer.
    Works for any entity type (region, product, category) — not Europe-specific.
    Cycle 84: never prepend on honest/exit failure copy.
    """
    if not isinstance(resp, dict):
        return resp
    # Exit / termination codes that mean no successful SQL rows.
    exit_or_term = str(
        resp.get("exit_code")
        or resp.get("termination_reason")
        or (getattr(ctx, "extra", {}) or {}).get("termination_reason")
        or ""
    ).lower()
    if any(
        x in exit_or_term
        for x in (
            "honest",
            "no_rows",
            "entity_not_found",
            "sql_exit",
            "schema_exhausted",
            "intent_mismatch",
        )
    ):
        return resp
    clar = ""
    corrections: list[tuple[str, str]] = []
    try:
        clar = str(
            (getattr(ctx, "extra", {}) or {}).get("clarified_question")
            or ""
        ).strip()
        raw = (getattr(ctx, "extra", {}) or {}).get("entity_corrections") or []
        corrections = [(str(a), str(b)) for a, b in raw if a and b and a != b]
    except Exception:  # noqa: BLE001
        clar, corrections = "", []
    if not clar or not corrections:
        return resp
    user_q = str(getattr(ctx, "question", "") or "").strip()
    if clar.rstrip("?").lower() == user_q.rstrip("?").lower() and clar == user_q:
        # Only casing in question text identical after rewrite edge-case
        pass
    out = dict(resp)
    qa = str(out.get("query_answer") or "").strip()
    if qa and _answer_looks_like_failure(qa):
        return resp
    if qa:
        out["query_answer"] = prepend_did_you_mean(qa, clar)
    fa = out.get("final_answer")
    if isinstance(fa, dict):
        fa = dict(fa)
        fqa = str(fa.get("query_answer") or "").strip()
        if fqa and _answer_looks_like_failure(fqa):
            return resp
        if fqa:
            fa["query_answer"] = prepend_did_you_mean(fqa, clar)
        out["final_answer"] = fa
    return out

"""Hybrid docs retrieval (search index + SQL doc tables) + answer + S13 critic."""
from __future__ import annotations

import json
from typing import Any

from aurix.db import execute_readonly
from aurix.knowledge import Knowledge, strip_guess
from aurix.llm import chat_json
from aurix.status import Status
from aurix.trace import get_trace


def _search_index(query: str, top: int = 5) -> list[dict[str, Any]]:
    try:
        from metadata import search_client

        hits = []
        for r in search_client.search(search_text=query, top=top):
            hits.append(
                {
                    "source": r.get("PDF_Name") or r.get("documentId") or "index",
                    "content": (r.get("content") or "")[:1200],
                }
            )
        return hits
    except Exception:  # noqa: BLE001
        return []


def _search_sql_doc_tables(kb: Knowledge, query: str, top: int = 5) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    # Prefer explicitly declared doc_tables; otherwise discover PDF_Name tables from profiles
    declared = [s for s in kb.doc_sources() if s.get("kind") == "sql_table"]
    tables = declared
    if not tables:
        for p in kb.profiles:
            cols = {str(c.get("name") or "").lower() for c in (p.get("columns") or [])}
            if "pdf_name" in cols and "content" in cols:
                tables.append(
                    {"schema": p.get("schema"), "name": p.get("name"), "dataset": None}
                )
    # de-dupe
    seen = set()
    for t in tables:
        key = f"{t.get('schema')}.{t.get('name')}".lower()
        if key in seen or not t.get("schema") or not t.get("name"):
            continue
        seen.add(key)
        sch, name = t["schema"], t["name"]
        # parameterized-ish: escape single quotes in query tokens
        tokens = [w for w in query.split() if len(w) > 3][:5]
        if not tokens:
            continue
        like = " OR ".join(
            f"Content LIKE N'%{tok.replace(chr(39), chr(39)+chr(39))}%'" for tok in tokens
        )
        sql = (
            f"SELECT TOP ({top}) PDF_Name, LEFT(Content, 800) AS content "
            f"FROM [{sch}].[{name}] WHERE {like}"
        )
        try:
            rows = execute_readonly(sql, timeout_s=kb.settings.sql_timeout_s)
            for row in rows:
                hits.append(
                    {
                        "source": row.get("PDF_Name") or f"{sch}.{name}",
                        "content": row.get("content") or "",
                    }
                )
        except Exception:  # noqa: BLE001
            continue
    return hits[:top]


def answer_docs(kb: Knowledge, question: str) -> tuple[Status, str, list[str]]:
    tr = get_trace()
    chunks = _search_index(question) + _search_sql_doc_tables(kb, question)
    if not chunks:
        tr.mark("docs_empty")
        return Status.OK, "not found in documents", []

    data = chat_json(
        "You answer ONLY from provided document chunks. JSON "
        '{"answer":"...","sources":["file.pdf"]}. If insufficient, answer '
        '"not found in documents".',
        json.dumps({"question": question, "chunks": chunks}, ensure_ascii=False),
        agent="llm_answer_maker",
        timeout_s=kb.settings.llm_timeout_s,
    )
    answer = strip_guess(str(data.get("answer") or ""))
    sources = [str(s) for s in (data.get("sources") or [])]

    # S13 critic (JEV) — fail → not found
    try:
        from jev_client import jev_critic_check

        crit = jev_critic_check(question, answer, chunks)
        if isinstance(crit, dict) and crit.get("block"):
            tr.mark("docs_s13_fail")
            return Status.OK, "not found in documents", sources
    except Exception:  # noqa: BLE001
        # fail-closed for critic errors on docs: do not invent
        if not answer or answer.lower().startswith("not found"):
            return Status.OK, "not found in documents", sources

    if not answer:
        answer = "not found in documents"
    if sources:
        answer = answer + "\nSources: " + ", ".join(sources)
    tr.mark("docs_ok", chunks=len(chunks))
    return Status.OK, answer, sources

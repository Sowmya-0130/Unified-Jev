"""Dynamic Streamlit headers from pipeline response_type (no hardcoded Final Answer)."""
from __future__ import annotations

TYPE_DATABASE = "database"
TYPE_DOCUMENTS = "documents"
TYPE_COMBINED = "combined"


def response_type_for_analysis(analysis_type: str, *, partial_docs_pending: bool = False) -> str:
    at = (analysis_type or "").strip().lower()
    if "both" in at:
        return TYPE_COMBINED
    if at.startswith("semantic") or "semantic" in at:
        return TYPE_DOCUMENTS
    return TYPE_DATABASE


def answer_section_header(
    response_type: str,
    *,
    partial_docs_pending: bool = False,
    partial_sql_pending: bool = False,
) -> str:
    if response_type == TYPE_COMBINED:
        return "### ✨ Combined Answer"
    if response_type == TYPE_DOCUMENTS or (partial_sql_pending and response_type != TYPE_DATABASE):
        return "### 📄 Document Insights"
    if partial_docs_pending:
        return "### 📊 Database Answer"
    return "### 📊 Database Answer"


PARTIAL_DOCS_NOTE = (
    "_Here is the database result. I am still analyzing the documents in the background..._"
)

PARTIAL_SQL_NOTE = (
    "_Here are the document insights. I am still fetching database results in the background..._"
)

DB_SECTION_HEADER = "### 📊 Database Insights"
DOC_SECTION_HEADER = "### 📄 Document Analysis"
COMBINED_HEADER = "### ✨ Combined Answer"


def _strip_partial_notes(text: str) -> str:
    t = (text or "").strip()
    for note in (PARTIAL_DOCS_NOTE, PARTIAL_SQL_NOTE):
        t = t.replace(note, "").strip()
    return t


def format_combined_answer_markdown(
    *,
    query_answer: str = "",
    llm_answer: str = "",
    pending_note: str = "",
) -> str:
    """Stable combined layout for Both route (no flicker between partial and final)."""
    qa = _strip_partial_notes(query_answer)
    la = _strip_partial_notes(llm_answer)
    parts: list[str] = []
    if qa:
        parts.append(f"{DB_SECTION_HEADER}\n\n{qa}")
    if qa and la:
        parts.append("---")
    if la:
        parts.append(f"{DOC_SECTION_HEADER}\n\n{la}")
    if pending_note and pending_note.strip():
        parts.append(pending_note.strip())
    if not parts:
        return ""
    return "\n\n".join(parts)


def format_live_answer_buffer(sql_body: str, doc_body: str, *, pending_note: str = "") -> str:
    return format_combined_answer_markdown(
        query_answer=sql_body,
        llm_answer=doc_body,
        pending_note=pending_note,
    )
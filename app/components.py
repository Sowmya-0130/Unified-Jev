"""Rendering helpers for one assistant turn (live streaming and history replay share them)."""
from __future__ import annotations

import html
from typing import Any

import streamlit as st

SECTION_TITLES = {"database": "From the database", "insight": "Insight", "documents": "From the documents"}
CURSOR = " ▍"


class TurnView:
    """Placeholders for one assistant turn, filled as events arrive."""

    def __init__(self, show_steps: bool) -> None:
        self.status = st.status("Thinking…", expanded=False) if show_steps else None
        self.steps_ph = self.status.empty() if self.status else None
        self.database = st.empty()
        self.insight = st.empty()
        self.documents = st.empty()
        self.extras = st.container()
        self.text = {"database": "", "insight": "", "documents": ""}
        self.steps: list[dict[str, Any]] = []
        self.sql: str | None = None
        self.sources: list[str] = []
        self.dual = False

    # ---------------------------------------------------------------- events
    def on_event(self, ev) -> None:
        t = ev.type
        if t == "step":
            self.steps.append(ev.data)
            if self.steps_ph is not None:
                self.steps_ph.markdown(steps_markdown(self.steps))
        elif t == "status" and self.status is not None:
            self.status.update(label=ev.text)
        elif t == "token" and ev.section in self.text:
            self.text[ev.section] += ev.text
            self._paint(ev.section, streaming=True)
        elif t in {"replace", "table"} and ev.section in self.text:
            self.text[ev.section] = ev.text
            self._paint(ev.section)
        elif t == "sql":
            self.sql = ev.text
        elif t == "sources":
            self.sources = list(ev.data.get("sources") or [])

    def _paint(self, section: str, *, streaming: bool = False) -> None:
        self.dual = bool(self.text["database"] and self.text["documents"])
        for name in ("database", "documents"):
            body = self.text[name]
            ph = getattr(self, name)
            if not body:
                ph.empty()
                continue
            head = f'<div class="aurix-section">{SECTION_TITLES[name]}</div>\n\n' if self.dual else ""
            ph.markdown(head + body + (CURSOR if streaming and name == section else ""), unsafe_allow_html=True)
        if self.text["insight"]:
            body = html.escape(self.text["insight"]) + (CURSOR if streaming and section == "insight" else "")
            self.insight.markdown(f'<div class="aurix-insight">{body}</div>', unsafe_allow_html=True)
        else:
            self.insight.empty()

    def finish(self, resp: dict[str, Any]) -> None:
        for name in ("database", "insight", "documents"):
            self._paint(name)
        status = str(resp.get("status"))
        if not any(self.text.values()):
            message = resp.get("clarifying_question") or resp.get("answer") or ""
            if message:
                self.database.markdown(str(message))
        if self.status is not None:
            label = {"OK": "Answered", "CLARIFY": "Needs your choice", "NO_ROWS": "No matching data",
                     "REFUSED": "Blocked by safety check", "OUT_OF_SCOPE": "Out of scope",
                     "ERROR": "Could not answer"}.get(status, status)
            total = float(resp.get("latency_ms") or 0) / 1000
            self.status.update(label=f"{label} · {total:.1f}s", state="complete" if status != "ERROR" else "error")
        with self.extras:
            render_extras(resp, self.sql or resp.get("sql"), self.sources or resp.get("sources") or [])


def steps_markdown(steps: list[dict[str, Any]]) -> str:
    rows = ["| Step | Decision | Time | Detail |", "|---|---|---|---|"]
    for s in steps:
        ms = s.get("ms")
        dur = f"{ms / 1000:.2f}s" if isinstance(ms, (int, float)) else ""
        detail = str(s.get("detail") or "").replace("|", "/")[:140]
        rows.append(f"| {s.get('agent')} | **{s.get('decision')}** | {dur} | {detail} |")
    return "\n".join(rows)


def render_extras(resp: dict[str, Any], sql: str | None, sources: list[str]) -> None:
    if sources:
        with st.expander(f"Sources ({len(sources)})"):
            for src in sources:
                st.markdown(f"- {src}")
    if sql:
        with st.expander("SQL query"):
            st.code(sql, language="sql")
    chips = []
    if resp.get("route"):
        chips.append({"SQL": "Database", "DOCS": "Documents", "BOTH": "Database + documents"}.get(resp["route"], resp["route"]))
    if resp.get("dataset"):
        chips.append(str(resp["dataset"]))
    if resp.get("cache_hit"):
        chips.append("cached")
    if resp.get("latency_ms") is not None:
        first = resp.get("first_answer_ms")
        timing = f"{float(resp['latency_ms']) / 1000:.1f}s"
        if first and not resp.get("cache_hit") and float(first) < float(resp["latency_ms"]) - 200:
            timing = f"first answer {float(first) / 1000:.1f}s · total {timing}"
        chips.append(timing)
    if chips:
        st.markdown('<div class="aurix-meta">' + "".join(f'<span class="aurix-chip">{html.escape(c)}</span>' for c in chips)
                    + "</div>", unsafe_allow_html=True)


def render_history_turn(msg: dict[str, Any], show_steps: bool) -> None:
    """Replay a finished assistant turn from the stored response."""
    resp = msg.get("response") or {}
    sections = resp.get("sections") or {}
    if show_steps and resp.get("steps"):
        with st.expander("Thought process"):
            st.markdown(steps_markdown(resp["steps"]))
    dual = bool(sections.get("database") and sections.get("documents"))
    if sections:
        for name in ("database", "insight", "documents"):
            body = sections.get(name)
            if not body:
                continue
            if name == "insight":
                st.markdown(f'<div class="aurix-insight">{html.escape(body)}</div>', unsafe_allow_html=True)
            else:
                head = f'<div class="aurix-section">{SECTION_TITLES[name]}</div>\n\n' if dual else ""
                st.markdown(head + body, unsafe_allow_html=True)
    else:
        st.markdown(str(resp.get("clarifying_question") or resp.get("answer") or ""))
    render_extras(resp, resp.get("sql"), resp.get("sources") or [])

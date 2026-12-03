"""AURIX chat UI (Streamlit): streamed answers, live thought process, clarification pills, citations."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

import streamlit as st

from app.components import TurnView, render_history_turn
from app.styles import CSS, HEADER_HTML

st.set_page_config(page_title="AURIX", page_icon=":material/auto_awesome:", layout="centered")

ASSISTANT_AVATAR = ":material/auto_awesome:"


@st.cache_resource(show_spinner=False)
def _suggestions() -> list[str]:
    """Example questions for the empty chat screen, from knowledge/descriptions.yaml (ui_suggestions).
    Kept in the knowledge files, not in code, so every deployment shows questions about its own data."""
    from integrations.knowledge import load_knowledge

    try:
        items = (load_knowledge().descriptions or {}).get("ui_suggestions") or []
    except Exception:  # noqa: BLE001
        items = []
    return [str(q) for q in items if str(q).strip()][:3]


@st.cache_resource(show_spinner=False)
def _warm() -> dict[str, Any]:
    """Once per server process: DB pool, LLM client, embeddings, document index, JEV."""
    from core.api import warm_runtime

    t0 = time.perf_counter()
    report = warm_runtime()
    report["ui_seconds"] = round(time.perf_counter() - t0, 1)
    return report


@st.cache_resource(show_spinner=False)
def _datasets() -> list[tuple[str, str]]:
    from integrations.knowledge import load_knowledge

    kb = load_knowledge()
    out = []
    for d in kb.datasets.get("datasets") or []:
        ds_id = str(d.get("id") or "")
        if ds_id and not kb.is_internal(ds_id):
            out.append((ds_id, str(d.get("label") or d.get("name") or ds_id)))
    return sorted(out, key=lambda x: x[1].lower())


def _state() -> dict[str, Any]:
    ss = st.session_state
    ss.setdefault("messages", [])
    ss.setdefault("pending", None)  # {"question": str, "dataset_pick": str | None}
    ss.setdefault("show_steps", True)
    ss.setdefault("chat_id", uuid.uuid4().hex[:8])
    return ss


def _sidebar(ss) -> str | None:
    with st.sidebar:
        st.markdown("### ✦ AURIX")
        if st.button("New chat", use_container_width=True):
            ss.messages, ss.pending, ss.chat_id = [], None, uuid.uuid4().hex[:8]
            st.rerun()
        options = [("", "Auto (recommended)")] + _datasets()
        labels = [label for _, label in options]
        idx = st.selectbox("Dataset", range(len(options)), format_func=lambda i: labels[i], index=0,
                           help="Auto lets AURIX pick the dataset and ask when unsure.")
        ss.show_steps = st.toggle("Show thought process", value=ss.show_steps)
        with st.expander("System status"):
            report = _warm()
            st.caption(f"Warm-up {report.get('seconds', '?')}s · JEV {report.get('jev')}")
            st.caption(f"DB pool {report.get('db_pool')} · docs {report.get('doc_chunks', '?')} chunks")
        st.caption("Answers come only from your databases and documents. Every answer is safety-checked "
                   "and verified against its source before it is shown.")
        return options[idx][0] or None


def _feedback(msg: dict[str, Any], i: int) -> None:
    resp = msg.get("response") or {}
    if str(resp.get("status")) != "OK" or msg.get("feedback"):
        if msg.get("feedback"):
            st.caption("Thanks for the feedback.")
        return
    c1, c2, _ = st.columns([1, 1, 8])
    if c1.button("👍", key=f"up_{i}", help="Correct answer"):
        msg["feedback"] = "up"
        _log_feedback(msg, "up")
        if resp.get("sql") and resp.get("dataset"):
            from agents.sql_examples import add_example
            from integrations.knowledge import load_knowledge

            add_example(load_knowledge(), str(resp["dataset"]), msg.get("question", ""), str(resp["sql"]))
        st.rerun()
    if c2.button("👎", key=f"down_{i}", help="Wrong or unhelpful"):
        msg["feedback"] = "down"
        _log_feedback(msg, "down")
        st.rerun()


def _log_feedback(msg: dict[str, Any], verdict: str) -> None:
    from core.config import load_settings

    resp = msg.get("response") or {}
    path = load_settings().log_dir / "feedback.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": time.time(), "verdict": verdict, "question": msg.get("question"),
                             "request_id": resp.get("request_id"), "status": resp.get("status"),
                             "sql": resp.get("sql"), "dataset": resp.get("dataset")}) + "\n")


def _clarify_pills(ss, msg: dict[str, Any], i: int) -> None:
    """Options belong to this turn only; choosing one clears them and re-asks with that dataset."""
    opts = msg.get("options") or []
    if not opts:
        return
    cols = st.columns(min(3, len(opts)))
    for j, opt in enumerate(opts):
        label = str(opt.get("label") or opt.get("dataset") or opt.get("id"))
        if cols[j % len(cols)].button(label, key=f"pick_{ss.chat_id}_{i}_{j}", use_container_width=True):
            msg["options"] = []  # stale buttons disappear
            msg["picked"] = label
            ss.pending = {"question": msg["question"], "dataset_pick": str(opt.get("dataset") or opt.get("id")),
                          "repeat": True}
            st.rerun()


def _with_pending_value(ss, text: str, picked: str | None) -> tuple[str, str | None]:
    """AURIX just asked for a value ("Which customer id?"); a short reply is that value, so the original
    question is asked again with it, on the same dataset. Anything longer is a new question."""
    last = next((m for m in reversed(ss.messages[:-1]) if m.get("role") == "assistant"), None)
    need = ((last or {}).get("response") or {}).get("needs_value") or {}
    if need.get("question") and len(text.split()) <= 4:
        need_q, ss_need = str(need["question"]), need
        last["response"] = {**last["response"], "needs_value": None}  # answered: one-shot
        return f"{need_q.rstrip(' ?.!')} {text}", str(ss_need.get("dataset") or "") or picked
    return text, picked


def _ask(ss, question: str, dataset_pick: str | None) -> None:
    from core.api import stream_pipeline

    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        view = TurnView(ss.show_steps)
        resp: dict[str, Any] = {}
        try:
            for ev in stream_pipeline(question, session={"dataset_pick": dataset_pick}):
                if ev.type == "final":
                    resp = ev.data["response"]
                else:
                    view.on_event(ev)
        except Exception as exc:  # noqa: BLE001 - never show a traceback to the user
            resp = {"status": "ERROR", "answer": "I could not complete that request. Please try again.",
                    "error": type(exc).__name__}
        view.finish(resp)
    ss.messages.append({"role": "assistant", "question": question, "response": resp,
                        "options": resp.get("options") if str(resp.get("status")) == "CLARIFY" else []})
    st.rerun()


def main() -> None:
    ss = _state()
    st.html(CSS)  # style block: st.html applies it on current Streamlit versions
    st.markdown(HEADER_HTML, unsafe_allow_html=True)  # markdown keeps the embedded logo image
    with st.spinner("Starting AURIX — warming connections and indexes…"):
        _warm()
    picked = _sidebar(ss)

    if not ss.messages and not ss.pending:
        st.markdown('<div class="aurix-empty"><h2>What would you like to know?</h2>'
                    "<p>Ask about your data or your documents.</p></div>", unsafe_allow_html=True)
        suggestions = _suggestions()
        cols = st.columns(len(suggestions)) if suggestions else []
        for c, text in zip(cols, suggestions):
            if c.button(text, use_container_width=True):
                ss.pending = {"question": text, "dataset_pick": picked}
                st.rerun()

    for i, msg in enumerate(ss.messages):
        if msg["role"] == "user":
            with st.chat_message("user"):
                st.markdown(msg["content"])
            continue
        with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
            render_history_turn(msg, ss.show_steps)
            if msg.get("picked"):
                st.caption(f"You chose: {msg['picked']}")
            _clarify_pills(ss, msg, i)
            _feedback(msg, i)

    if ss.pending:
        pending, ss.pending = ss.pending, None
        if not pending.get("repeat"):  # a clarification pick re-asks the same turn: no duplicate bubble
            ss.messages.append({"role": "user", "content": pending["question"]})
            with st.chat_message("user"):
                st.markdown(pending["question"])
        _ask(ss, pending["question"], pending.get("dataset_pick"))

    question = st.chat_input("Ask about your data or documents…")
    if question and question.strip():
        ss.messages.append({"role": "user", "content": question.strip()})
        with st.chat_message("user"):
            st.markdown(question.strip())
        # A clarification pick is one-shot: a new question never inherits it.
        for m in ss.messages:
            if m.get("role") == "assistant":
                m["options"] = []
        _ask(ss, *_with_pending_value(ss, question.strip(), picked))


if __name__ == "__main__":
    main()
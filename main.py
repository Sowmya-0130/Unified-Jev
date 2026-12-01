"""AURIX Streamlit UI — same layout as before; backend loads via cached aurix_core."""
# ── Windows ODBC guard (I-10) ────────────────────────────────────────────────
# Must be the FIRST executable lines: load the ODBC driver DLL before
# numpy/OpenBLAS (pulled in by streamlit→pandas) can corrupt ODBC state.
import sys
if sys.platform == "win32":
    import ctypes as _ctypes
    import logging as _logging
    try:
        _ctypes.windll.LoadLibrary("msodbcsql18.dll")
        _logging.getLogger(__name__).debug("main.py: ODBC DLL pre-loaded OK")
    except (AttributeError, OSError) as _e:
        _logging.getLogger(__name__).warning("main.py: ODBC DLL pre-load failed (%s)", _e)
    del _ctypes, _logging

if sys.platform == "win32":
    from i05_asyncio_filter import install_win_connection_reset_filter

    install_win_connection_reset_filter()

import hashlib
import logging
import re
import threading
import time
import uuid
import warnings
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

# Cycle 71/93: process-local always-warm core (never st.cache_resource from ask threads).
# Preserve these across Streamlit reruns; top-level reruns otherwise recreate the Event
# and launch duplicate eager-warm threads.
_CORE_LOCK = globals().get("_CORE_LOCK") or threading.Lock()
_CORE_MOD = globals().get("_CORE_MOD")
_CORE_WARM_DONE = globals().get("_CORE_WARM_DONE") or threading.Event()
_CORE_WARM_ERROR = globals().get("_CORE_WARM_ERROR")
_JOB_LOCK = globals().get("_JOB_LOCK") or threading.Lock()
_ACTIVE_JOB = globals().get("_ACTIVE_JOB")
if not isinstance(_ACTIVE_JOB, dict) or "future" in _ACTIVE_JOB:
    _ACTIVE_JOB = {}

warnings.filterwarnings("ignore", message=".*flaml.automl.*", category=UserWarning)


class _AutogenUnknownModelCostFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if "is not found. The cost will be 0" in msg:
            return False
        if 'add field {"price"' in msg and "config_list" in msg:
            return False
        return True


logging.getLogger("autogen.oai.client").addFilter(_AutogenUnknownModelCostFilter())

import streamlit as st

from API_unified import AURIX_LOGO_URL, AURIX_V2


@st.cache_resource(show_spinner=False)
def _start_v2_runtime_warm() -> tuple[ThreadPoolExecutor, Future[None]]:
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="aurix-v2-warm")
    future = executor.submit(_warm_v2_runtime)
    return executor, future


def _warm_v2_runtime() -> None:
    from aurix.pipeline import warm_runtime

    warm_runtime()


_WARM_BACKEND = "v2" if AURIX_V2 else "v1"
_WARM_STATE = st.session_state.get("_AURIX_WARM_STATE")
if not isinstance(_WARM_STATE, dict) or _WARM_STATE.get("backend") != _WARM_BACKEND:
    _WARM_STATE = {
        "backend": _WARM_BACKEND,
        "done": threading.Event(),
        "error": None,
    }
    st.session_state["_AURIX_WARM_STATE"] = _WARM_STATE
_CORE_WARM_DONE = _WARM_STATE["done"]
_CORE_WARM_ERROR = _WARM_STATE.get("error")


def _set_warm_error(message: str | None, state: dict | None = None) -> None:
    global _CORE_WARM_ERROR
    _CORE_WARM_ERROR = message
    target = state if state is not None else _WARM_STATE
    target["error"] = message


def _ensure_v2_runtime_warm() -> None:
    if not AURIX_V2 or _CORE_WARM_DONE.is_set():
        return
    from aurix.pipeline import runtime_is_warm

    if runtime_is_warm():
        _set_warm_error(None)
        _CORE_WARM_DONE.set()
        return
    _, future = _start_v2_runtime_warm()
    if not future.done():
        return
    try:
        future.result()
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).exception("v2 startup warm failed")
        _set_warm_error(f"{type(exc).__name__}: {exc}")
    else:
        _set_warm_error(None)
    finally:
        _CORE_WARM_DONE.set()


def _aurix_cache_token() -> str:
    """Bust Streamlit cache when backend or .env changes (avoids stale DNS / preflight messages)."""
    root = Path(__file__).resolve().parent
    parts: list[str] = []
    for name in (
        "aurix_core.py",
        "API_unified.py",
        "azure_health.py",
        "azure_openai_endpoint.py",
        "azure_llm_runtime.py",
        ".env",
    ):
        path = root / name
        if path.is_file():
            parts.append(f"{name}:{path.stat().st_mtime_ns}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def _ui_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _is_meaningful_analysis_type(text: str) -> bool:
    if not text or text.lower() in ("n/a", "none"):
        return False
    lowered = text.lower()
    if "dont change the type" in lowered or "do not change the type" in lowered:
        return False
    return True


_INTERNAL_REASONING = frozenset(
    {
        "pipeline_sql_exit",
        "safety_gate_sql_blocked",
        "request_timeout",
        "pipeline_sql_honest_template",
        "sql_fast_fail",
        "sql_schema_exhausted",
    }
)


def _thought_process_lines(final_output: dict) -> list[tuple[str, str]]:
    """Rows for the thought-process panel: the v2 request timeline (who decided what)."""
    lines: list[tuple[str, str]] = []
    steps = final_output.get("steps")
    if isinstance(steps, list) and steps:
        for s in steps:
            if not isinstance(s, dict):
                continue
            ms = s.get("ms")
            took = f" ({ms / 1000:.2f}s)" if isinstance(ms, (int, float)) else ""
            detail = _ui_text(s.get("detail"))
            value = f"{_ui_text(s.get('decision'))}{took}" + (f" — {detail}" if detail else "")
            lines.append((_ui_text(s.get("agent")), value))
        return lines
    analysis_type = _ui_text(final_output.get("analysis_type"))
    if _is_meaningful_analysis_type(analysis_type):
        lines.append(("Analysis Type", analysis_type))
    database_name = _ui_text(final_output.get("database_name"))
    if database_name and database_name.lower() not in ("n/a", "none"):
        lines.append(("Database Used", database_name))
    # Cycle 84: surface tables already tried (honesty when SQL empty/honest).
    searched = final_output.get("searched_tables") or []
    if isinstance(searched, list) and searched:
        shown = ", ".join(str(t) for t in searched[:6] if str(t).strip())
        if shown:
            lines.append(("Tables checked", shown + ("…" if len(searched) > 6 else "")))
    selected = _ui_text(final_output.get("selected_table"))
    if selected and selected.lower() not in ("n/a", "none"):
        lines.append(("Selected table", selected))
    reasoning = _ui_text(final_output.get("Reasoning"))
    if (
        reasoning
        and reasoning.lower() not in ("n/a", "none")
        and reasoning not in _INTERNAL_REASONING
        and not reasoning.startswith("pipeline_")
    ):
        lines.append(("Reasoning", reasoning))
    return lines


def _is_both_independent(final_output: dict) -> bool:
    at = _ui_text(final_output.get("analysis_type"))
    if at == "Both-independent":
        return True
    return "both-independent" in _ui_text(final_output.get("Reasoning")).lower()


def _is_user_facing_exit(final_output: dict) -> bool:
    """v2: refused / out-of-scope / no-rows / error answers are shown as plain text."""
    return _ui_text(final_output.get("status")) in {"REFUSED", "OUT_OF_SCOPE", "NO_ROWS", "ERROR"}


def _response_type_key(final_output: dict) -> str:
    from response_ui import response_type_for_analysis

    rt = _ui_text(final_output.get("response_type"))
    if not rt:
        rt = response_type_for_analysis(_ui_text(final_output.get("analysis_type")))
    return rt


def _combined_answer_markdown(final_output: dict) -> str:
    from response_ui import format_combined_answer_markdown

    return format_combined_answer_markdown(
        query_answer=_ui_text(final_output.get("query_answer")),
        llm_answer=_ui_text(final_output.get("llm_answer")),
    )


def _assistant_text_from_output(final_output: dict) -> str:
    fa = final_output.get("final_answer") or {}
    if not isinstance(fa, dict):
        fa = {}
    qa = _ui_text(final_output.get("query_answer") or fa.get("query_answer"))
    la = _ui_text(final_output.get("llm_answer") or fa.get("llm_answer"))
    if qa and la:
        return f"{qa}\n\n{la}"
    return qa or la or _ui_text(final_output.get("answer"))


def _append_chat_turn(user_q: str, final_output: dict) -> None:
    from chat_memory import trim_chat_history

    assistant = _assistant_text_from_output(final_output)
    if not (user_q or "").strip() or not assistant:
        return
    hist = list(st.session_state.get("chat_history") or [])
    hist.append({"user": user_q.strip(), "assistant": assistant})
    st.session_state.chat_history = trim_chat_history(hist, max_pairs=3)


def _display_answer_text(text: str) -> None:
    from API_unified import STREAMING_ENABLED
    from ui_sanitize import strip_dangerous_html

    # Template answers may already be html.escape'd — strip tags only here.
    safe = strip_dangerous_html(text)
    # Stream like ChatGPT/Claude whenever enabled (short answers included).
    if STREAMING_ENABLED and safe and len(safe) > 24:
        def _chunks():
            step = 28
            for i in range(0, len(safe), step):
                yield safe[i : i + step]

        st.write_stream(_chunks)
    else:
        st.markdown(safe)


def _render_answer_blocks(
    final_output: dict,
    *,
    pending_q: str = "",
    user_msg_idx: int | None = None,
    assistant_msg_idx: int | None = None,
) -> None:
    query_answer = _ui_text(final_output.get("query_answer"))
    llm_answer = _ui_text(final_output.get("llm_answer"))
    sections = final_output.get("both_sections")

    # AURIX v2 CLARIFY → option buttons (selection is bound to this turn).
    if str(final_output.get("status") or "").upper() == "CLARIFY":
        selection = final_output.get("_clarify_selection")
        if isinstance(selection, dict):
            st.caption(f"Selected: {_ui_text(selection.get('label'))}")
            return
        cq = _ui_text(final_output.get("clarifying_question")) or "Which dataset should I use?"
        st.markdown(cq)
        opts = final_output.get("options") or []
        if not pending_q:
            for msg in reversed(st.session_state.get("messages") or []):
                if msg.get("role") == "user":
                    pending_q = _ui_text(msg.get("content"))
                    break
        cols = st.columns(min(3, max(1, len(opts))))
        for i, opt in enumerate(opts):
            label = _ui_text(opt.get("label") or opt.get("dataset") or f"option {i+1}")
            # never show guess-verify crumbs
            label = label.replace("(guess — verify)", "").replace("(guess - verify)", "").strip()
            with cols[i % len(cols)]:
                if st.button(label, key=f"aurix_clarify_{final_output.get('request_id')}_{i}"):
                    picked_ds = opt.get("dataset") or opt.get("id")
                    if not pending_q or not picked_ds:
                        st.error("Could not resolve the selected dataset.")
                        return

                    messages = list(st.session_state.get("messages") or [])
                    if user_msg_idx is None:
                        user_msg_idx = next(
                            (
                                idx
                                for idx in range(len(messages) - 1, -1, -1)
                                if messages[idx].get("role") == "user"
                                and _ui_text(messages[idx].get("content")) == pending_q
                            ),
                            None,
                        )
                    if user_msg_idx is None or user_msg_idx >= len(messages):
                        st.error("Could not find the question for this dataset choice.")
                        return

                    messages[user_msg_idx]["dataset_selection"] = label
                    if (
                        assistant_msg_idx is not None
                        and 0 <= assistant_msg_idx < len(messages)
                        and messages[assistant_msg_idx].get("role") == "assistant"
                        and messages[assistant_msg_idx].get("output") is final_output
                    ):
                        messages.pop(assistant_msg_idx)
                    st.session_state.messages = messages

                    clarify_text = _assistant_text_from_output(final_output).strip()
                    history = list(st.session_state.get("chat_history") or [])
                    for history_idx in range(len(history) - 1, -1, -1):
                        entry = history[history_idx]
                        if (
                            entry.get("user") == pending_q.strip()
                            and entry.get("assistant") == clarify_text
                        ):
                            history.pop(history_idx)
                            break
                    st.session_state.chat_history = history
                    st.session_state.pop("aurix_dataset_pick", None)
                    final_output["_clarify_selection"] = {
                        "dataset": str(picked_ds),
                        "label": label,
                    }
                    _ensure_pipeline_job(pending_q, dataset_pick=str(picked_ds))
                    st.rerun(scope="app")
        return

    answer = _ui_text(final_output.get("answer"))
    if answer and not (query_answer or llm_answer):
        _display_answer_text(answer)
        return

    if _is_user_facing_exit(final_output):
        body = query_answer or llm_answer
        if body:
            _display_answer_text(body)
            return

    if _is_both_independent(final_output) and (query_answer or llm_answer):
        from response_ui import format_combined_answer_markdown

        combined = format_combined_answer_markdown(
            query_answer=query_answer,
            llm_answer=llm_answer,
        )
        if combined:
            _display_answer_text(combined)
            return
        if isinstance(sections, list) and sections:
            for block in sections:
                body = _ui_text(block.get("body"))
                if body:
                    st.markdown(body)
        return

    if query_answer:
        at = _ui_text(final_output.get("analysis_type")).lower()
        if at.startswith("sql"):
            _display_answer_text(query_answer)
        else:
            from ui_sanitize import escape_html

            st.markdown(
                f'<div style="color:#3498db; font-size:20px; padding:10px; border-radius:5px;">'
                f"{escape_html(query_answer)}</div>",
                unsafe_allow_html=True,
            )
    if llm_answer:
        from ui_sanitize import escape_html

        st.markdown(
            f'<div style="color:#ed4965; font-size:20px; padding:10px; border-radius:5px;">'
            f"{escape_html(llm_answer)}</div>",
            unsafe_allow_html=True,
        )


def _show_thought_process_panel(final_output: dict) -> bool:
    """Show the panel whenever the v2 timeline is present."""
    if isinstance(final_output.get("steps"), list) and final_output.get("steps"):
        return True
    analysis_type = _ui_text(final_output.get("analysis_type"))
    reasoning = _ui_text(final_output.get("Reasoning"))
    return _is_meaningful_analysis_type(analysis_type) or bool(reasoning)


def _extract_generated_sql(final_output: dict) -> str:
    """Best-effort SQL for Thought Process / Query expanders."""
    for key in ("generated_sql", "query", "executed_sql"):
        val = _ui_text(final_output.get(key))
        if val and re.search(r"\b(select|with)\b", val, re.I):
            return val
    jt = final_output.get("jev_trace") or {}
    lat = jt.get("latency") if isinstance(jt, dict) else {}
    if isinstance(lat, dict):
        sqls = lat.get("executed_sqls") or []
        if isinstance(sqls, list) and sqls:
            last = _ui_text(sqls[-1])
            if last:
                return last
    fa = final_output.get("final_answer") or {}
    if isinstance(fa, dict):
        for key in ("generated_sql", "query", "executed_sql"):
            val = _ui_text(fa.get(key))
            if val and re.search(r"\b(select|with)\b", val, re.I):
                return val
    return ""


def _backend_chat_history() -> list[dict]:
    from chat_memory import trim_chat_history

    pairs: list[dict] = []
    pending_user: str | None = None
    for msg in st.session_state.get("messages") or []:
        role = msg.get("role")
        content = _ui_text(msg.get("content"))
        if role == "user" and content:
            pending_user = content
        elif role == "assistant" and pending_user:
            pairs.append({"user": pending_user, "assistant": content})
            pending_user = None
    return trim_chat_history(pairs, max_pairs=3)


def _is_cache_hit(final_output: dict) -> bool:
    jt = final_output.get("jev_trace") or {}
    term = str(jt.get("termination_reason") or jt.get("termination") or "")
    if isinstance(jt.get("termination"), dict):
        term = str(jt["termination"].get("reason") or term)
    return bool(final_output.get("semantic_cache_hit") or term == "cache_hit")


def _answer_header_line(final_output: dict) -> str:
    """ChatGPT-style: no heavy section banner for plain DB answers."""
    from response_ui import COMBINED_HEADER, answer_section_header

    rt = _response_type_key(final_output)
    if rt == "combined":
        return COMBINED_HEADER
    # Docs / partial routes still get a light section label.
    if rt == "documents" or final_output.get("docs_pending") or final_output.get("sql_pending"):
        return answer_section_header(
            rt,
            partial_docs_pending=bool(final_output.get("docs_pending")),
            partial_sql_pending=bool(final_output.get("sql_pending")),
        )
    return ""


def _llm_usage_line(final_output: dict) -> str:
    usage = final_output.get("llm_usage")
    if not isinstance(usage, dict):
        jt = final_output.get("jev_trace") or {}
        lat = jt.get("latency") if isinstance(jt, dict) else {}
        if isinstance(lat, dict):
            try:
                from llm_telemetry import usage_summary_from_latency

                usage = usage_summary_from_latency(lat)
            except Exception:  # noqa: BLE001
                usage = lat.get("llm_tokens") or {}
    if not isinstance(usage, dict):
        return ""
    pt = int(usage.get("prompt_tokens") or 0)
    ct = int(usage.get("completion_tokens") or 0)
    if pt == 0 and ct == 0 and not usage.get("est_cost_usd"):
        return ""
    try:
        cost = float(usage.get("est_cost_usd") or 0.0)
    except (TypeError, ValueError):
        cost = 0.0
    return f"Tokens: {pt} + {ct} | Est. Cost: ${cost:.4f}"


def _termination_reason(final_output: dict) -> str:
    jt = final_output.get("jev_trace") or {}
    if not isinstance(jt, dict):
        return ""
    term = jt.get("termination_reason") or jt.get("termination") or ""
    if isinstance(term, dict):
        return str(term.get("reason") or "")
    lat = jt.get("latency") if isinstance(jt.get("latency"), dict) else {}
    if not term and isinstance(lat, dict):
        t2 = lat.get("termination")
        if isinstance(t2, dict):
            return str(t2.get("reason") or "")
        if t2:
            return str(t2)
    return str(term or "")


def _request_id(final_output: dict) -> str:
    jt = final_output.get("jev_trace") or {}
    if isinstance(jt, dict):
        rid = jt.get("request_id")
        if rid:
            return str(rid)
        lat = jt.get("latency")
        if isinstance(lat, dict) and lat.get("request_id"):
            return str(lat.get("request_id"))
    return ""


@st.fragment
def _feedback_controls(msg_idx: int, final_output: dict, question: str) -> None:
    """Thumbs feedback — fragment-scoped so the full chat/pipeline does not re-run."""
    state_key = f"feedback_choice_{msg_idx}"
    prior = st.session_state.get(state_key)
    if prior:
        label = "Helpful" if prior == "helpful" else "Not Helpful"
        st.caption(f"Thanks — marked as {label}.")
        return

    c1, c2, _ = st.columns([1.2, 1.4, 6])
    with c1:
        up = st.button("👍 Helpful", key=f"fb_up_{msg_idx}", use_container_width=True)
    with c2:
        down = st.button("👎 Not Helpful", key=f"fb_down_{msg_idx}", use_container_width=True)
    if not up and not down:
        return
    fb_type = "helpful" if up else "not_helpful"
    answer = _assistant_text_from_output(final_output)
    try:
        from feedback_logger import log_feedback

        path = log_feedback(
            request_id=_request_id(final_output),
            question=question,
            answer=answer,
            feedback_type=fb_type,
            termination_reason=_termination_reason(final_output),
        )
        st.session_state[state_key] = fb_type
        st.caption(f"Thanks — feedback saved ({path.name}).")
    except Exception:  # noqa: BLE001
        st.caption("Could not save feedback.")


def _render_assistant_body(
    final_output: dict,
    *,
    msg_idx: int | None = None,
    question: str = "",
) -> None:
    if _is_cache_hit(final_output):
        st.caption("Cached response")

    header = _answer_header_line(final_output)
    rt = _response_type_key(final_output)
    user_msg_idx = None
    if msg_idx is not None:
        user_msg_idx = next(
            (
                idx
                for idx in range(msg_idx - 1, -1, -1)
                if (st.session_state.messages[idx].get("role") or "") == "user"
            ),
            None,
        )
    if rt == "combined" and (
        _ui_text(final_output.get("query_answer")) or _ui_text(final_output.get("llm_answer"))
    ):
        body = _combined_answer_markdown(final_output)
        if body:
            if header:
                st.markdown(header)
            _display_answer_text(body)
        else:
            _render_answer_blocks(
                final_output,
                pending_q=question,
                user_msg_idx=user_msg_idx,
                assistant_msg_idx=msg_idx,
            )
    else:
        qa = _ui_text(final_output.get("query_answer"))
        la = _ui_text(final_output.get("llm_answer"))
        body = qa or la or _ui_text(final_output.get("answer"))
        if not body and isinstance(final_output.get("both_sections"), list):
            body = "\n\n".join(
                _ui_text(b.get("body"))
                for b in final_output.get("both_sections") or []
                if _ui_text(b.get("body"))
            )
        if body:
            if header:
                st.markdown(header)
            _display_answer_text(body)
        else:
            _render_answer_blocks(
                final_output,
                pending_q=question,
                user_msg_idx=user_msg_idx,
                assistant_msg_idx=msg_idx,
            )

    if msg_idx is not None:
        _feedback_controls(msg_idx, final_output, question)

    generated_sql = _extract_generated_sql(final_output)
    usage_line = _llm_usage_line(final_output)

    if _show_thought_process_panel(final_output) or generated_sql or usage_line:
        icons = {"Analysis Type": "🔧", "Database Used": "🗃️", "Reasoning": "💡"}
        thought_lines = _thought_process_lines(final_output)
        with st.expander("🤖 AI Thought Process", expanded=False):
            for label, value in thought_lines:
                icon = icons.get(label, "")
                st.markdown(f"**{icon} {label}:** {_ui_text(value).replace('*', chr(92) + '*')}")
            if usage_line:
                st.markdown(f"**💰 Usage:** {usage_line}")
            if generated_sql:
                st.markdown("**Generated SQL:**")
                st.code(generated_sql, language="sql")

    if generated_sql or final_output.get("query"):
        with st.expander("📜 Query & Explanation", expanded=False):
            st.code(generated_sql or final_output.get("query", "N/A"), language="sql")
            qe = _ui_text(final_output.get("query_explanation"))
            if qe and "takes query as input" not in qe.lower():
                st.markdown(f"**📖 Query Explanation:** {qe}")
            else:
                st.markdown("**📖 Query Explanation:** No additional details available.")

    if final_output.get("python_code"):
        with st.expander("🐍 Python Code & Execution", expanded=False):
            st.code(final_output.get("python_code", ""), language="python")
            pe = _ui_text(final_output.get("python_code_explanation"))
            if pe and "takes query as input" not in pe.lower():
                st.markdown(f"**📚 Code Explanation:** {pe}")
            else:
                st.markdown("**📚 Code Explanation:** No additional details available.")


def _pending_user_question() -> str | None:
    msgs = st.session_state.get("messages") or []
    if not msgs or msgs[-1].get("role") != "user":
        return None
    return _ui_text(msgs[-1].get("content"))


def _assistant_reply_exists_for(question: str) -> bool:
    msgs = st.session_state.get("messages") or []
    for index in range(len(msgs) - 1, -1, -1):
        message = msgs[index]
        if message.get("role") != "user":
            continue
        if _ui_text(message.get("content")) != question:
            return False
        return any(reply.get("role") == "assistant" for reply in msgs[index + 1 :])
    return False


def _chat_title_from_messages() -> str:
    for msg in st.session_state.get("messages") or []:
        if msg.get("role") == "user":
            t = _ui_text(msg.get("content"))
            if t:
                return t[:48] + ("…" if len(t) > 48 else "")
    return "New conversation"


def _clear_chat_session() -> None:
    _clear_pipeline_job()
    st.session_state.messages = []
    st.session_state.chat_history = []
    st.session_state.ui_answer_buf = {"sql": "", "docs": "", "pending_note": ""}
    st.session_state.pop("aurix_dataset_pick", None)
    try:
        if AURIX_V2:
            from aurix.pipeline import clear_pipeline_cache

            clear_pipeline_cache()
        else:
            core_clear = _aurix_core(_aurix_cache_token())
            core_clear.clear_answer_cache()
            from cache_manager import clear_all as clear_semantic_cache

            clear_semantic_cache()
    except Exception:  # noqa: BLE001
        pass


def _warm_error_response(message: str) -> dict:
    """User-visible exit when always-warm failed / timed out (no silent hang)."""
    msg = (message or "").strip() or "Backend not ready. Restart Streamlit and try again."
    return {
        "llm_answer": msg,
        "query_answer": "",
        "Reasoning": "warm_timeout",
        "final_answer": {"llm_answer": msg, "query_answer": ""},
    }


def _pipeline_session_key() -> str:
    key = st.session_state.get("_aurix_session_id")
    if not key:
        key = uuid.uuid4().hex
        st.session_state["_aurix_session_id"] = key
    return str(key)


def _clear_pipeline_job() -> None:
    session_key = _pipeline_session_key()
    job = st.session_state.pop("_pipeline_job", None)
    with _JOB_LOCK:
        active = _ACTIVE_JOB.get(session_key)
        if active is not None and (job is None or job is active):
            job = active
            _ACTIVE_JOB.pop(session_key, None)
        elif isinstance(job, dict) and active is job:
            _ACTIVE_JOB.pop(session_key, None)
    if not isinstance(job, dict):
        return
    try:
        from ui_event_bus import detach_queue, drain_all

        q = job.get("queue")
        if q is not None:
            drain_all(q)
        detach_queue()
    except Exception:  # noqa: BLE001
        pass
    ex = job.get("executor")
    if ex is not None:
        try:
            ex.shutdown(wait=False, cancel_futures=True)
        except TypeError:
            try:
                ex.shutdown(wait=False)
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass


def _warm_core_once(*, force: bool = False):
    """
    Single-flight import aurix_core + ODBC + catalog.
    Ask workers must wait on _CORE_WARM_DONE — not re-enter import.
    """
    global _CORE_MOD, _CORE_WARM_ERROR
    with _CORE_LOCK:
        if _CORE_MOD is not None and not force:
            _CORE_WARM_DONE.set()
            return _CORE_MOD
        try:
            try:
                from jev_trace import trace_stdout

                trace_stdout("eager warm: importing aurix_core…")
            except Exception:  # noqa: BLE001
                pass
            import aurix_core
            from catalog_runtime import bootstrap_catalog
            from metadata import warm_odbc_connection

            try:
                warm_odbc_connection()
            except Exception:  # noqa: BLE001
                pass
            try:
                from jev_trace import trace_stdout

                trace_stdout("eager warm: catalog bootstrap…")
            except Exception:  # noqa: BLE001
                pass
            bootstrap_catalog()
            _CORE_MOD = aurix_core
            _set_warm_error(None)
            try:
                from jev_trace import trace_stdout

                trace_stdout("eager warm: ready")
            except Exception:  # noqa: BLE001
                pass
            return _CORE_MOD
        except Exception as exc:  # noqa: BLE001
            _set_warm_error(f"{type(exc).__name__}: {exc}")
            try:
                from jev_trace import trace_stdout

                trace_stdout(f"eager warm failed: {_CORE_WARM_ERROR}")
            except Exception:  # noqa: BLE001
                pass
            return None
        finally:
            _CORE_WARM_DONE.set()


def _get_aurix_core_for_worker():
    """Return warm singleton only — never starts a second cold import under the lock."""
    if _CORE_MOD is not None:
        return _CORE_MOD
    if not _CORE_WARM_DONE.is_set():
        return None
    return _CORE_MOD


def _run_pipeline_in_worker(
    question: str,
    chat_history: list,
    cache_token: str,
    dataset_pick: str | None = None,
):
    """Ask worker: wait for always-warm, then get_final_answer (no cold import)."""
    del cache_token
    from API_unified import AURIX_V2

    if AURIX_V2:
        t0 = time.perf_counter()
        status = "ERROR"
        try:
            from aurix.pipeline import run_pipeline

            result = run_pipeline(question, session={"dataset_pick": dataset_pick})
            status = (
                str(result.get("status") or "UNKNOWN")
                if isinstance(result, dict)
                else "UNKNOWN"
            )
            return result
        finally:
            print(
                "[AURIX v2] worker done:",
                status,
                round(time.perf_counter() - t0, 2),
                "s",
                flush=True,
            )

    from API_unified import AURIX_WARM_WAIT_S

    try:
        from jev_trace import emit_user_progress, trace_stdout
        from progress_ui import STAGE_CONNECTING, STAGE_UNDERSTANDING

        trace_stdout("worker accepted question")
        emit_user_progress(STAGE_UNDERSTANDING)
        if not _CORE_WARM_DONE.is_set():
            emit_user_progress(STAGE_CONNECTING)
            trace_stdout("worker waiting for eager warm…")
    except Exception:  # noqa: BLE001
        pass

    if not _CORE_WARM_DONE.wait(timeout=float(AURIX_WARM_WAIT_S)):
        msg = (
            f"Backend did not become ready within {AURIX_WARM_WAIT_S:.0f}s. "
            "Check Azure SQL connectivity, then restart Streamlit."
        )
        try:
            from jev_trace import trace_stdout

            trace_stdout(msg)
        except Exception:  # noqa: BLE001
            pass
        return _warm_error_response(msg)

    if _CORE_WARM_ERROR and _CORE_MOD is None:
        msg = f"Backend warm failed: {_CORE_WARM_ERROR}"
        return _warm_error_response(msg)

    core = _get_aurix_core_for_worker()
    if core is None:
        # Last resort single-flight (eager warm disabled / race).
        core = _warm_core_once()
    if core is None:
        return _warm_error_response(
            _CORE_WARM_ERROR or "Backend not ready. Restart Streamlit and try again."
        )
    try:
        from jev_trace import trace_stdout

        trace_stdout("worker using warm core — pipeline start")
    except Exception:  # noqa: BLE001
        pass
    return core.get_final_answer(question, chat_history=chat_history)


def _ensure_pipeline_job(
    question: str, *, dataset_pick: str | None = None
) -> dict:
    """Start or reuse one pipeline job within the current Streamlit session."""
    import queue
    from contextvars import copy_context

    from progress_ui import STAGE_UNDERSTANDING, USER_PROGRESS_LABELS
    from ui_event_bus import attach_queue

    session_key = _pipeline_session_key()
    session_dataset_pick = st.session_state.get("aurix_dataset_pick")
    requested_dataset_pick = (
        dataset_pick if dataset_pick is not None else session_dataset_pick
    )
    with _JOB_LOCK:
        job = _ACTIVE_JOB.get(session_key)
        if (
            isinstance(job, dict)
            and job.get("question") == question
            and job.get("dataset_pick") == requested_dataset_pick
            and job.get("future") is not None
        ):
            st.session_state._pipeline_job = job
            return job
        sess = st.session_state.get("_pipeline_job")
        if (
            isinstance(sess, dict)
            and sess.get("question") == question
            and sess.get("dataset_pick") == requested_dataset_pick
            and sess.get("future") is not None
        ):
            _ACTIVE_JOB[session_key] = sess
            return sess

    # Only clear when starting a different / new question.
    _clear_pipeline_job()
    ui_q: queue.SimpleQueue = queue.SimpleQueue()
    attach_queue(ui_q)
    cache_token = _aurix_cache_token()
    history = _backend_chat_history()
    st.session_state.pop("aurix_dataset_pick", None)
    st.session_state.pop("_pipeline_fragment_unmounting", None)
    dataset_pick = requested_dataset_pick
    ex = ThreadPoolExecutor(max_workers=1)
    worker_context = copy_context()
    fut = ex.submit(
        worker_context.run,
        _run_pipeline_in_worker,
        question,
        history,
        cache_token,
        dataset_pick,
    )
    job = {
        "question": question,
        "dataset_pick": dataset_pick,
        "future": fut,
        "executor": ex,
        "queue": ui_q,
        "status": USER_PROGRESS_LABELS.get(STAGE_UNDERSTANDING, "Thinking..."),
    }
    with _JOB_LOCK:
        _ACTIVE_JOB[session_key] = job
    st.session_state._pipeline_job = job
    return job


def _poll_pipeline_job(job: dict, *, on_progress: object | None = None) -> dict | None:
    """Drain UI events briefly and return a result only when its future is done."""
    from progress_ui import USER_PROGRESS_LABELS
    from ui_event_bus import drain_all, drain_for

    ui_q = job.get("queue")
    fut = job.get("future")
    if ui_q is not None:
        # Non-blocking drain (get_nowait); brief yield when still running.
        events = drain_for(ui_q, timeout_ms=10) if not (fut and fut.done()) else drain_all(ui_q)
        for ev in events:
            if ev.get("kind") == "progress":
                label = USER_PROGRESS_LABELS.get(str(ev.get("stage") or ""))
                if label:
                    job["status"] = label
            if on_progress is not None:
                try:
                    on_progress(ev)
                except Exception:  # noqa: BLE001
                    pass
    if fut is None or not fut.done():
        return None
    return fut.result()


st.set_page_config(
    page_title="AURIX",
    layout="wide",
    initial_sidebar_state="expanded",
)

if AURIX_V2:
    _ensure_v2_runtime_warm()

st.markdown(
    """
<style>
div.block-container {
  max-width: 820px !important;
  padding-top: 1.5rem !important;
  padding-bottom: 6rem !important;
  margin-left: auto !important;
  margin-right: auto !important;
}
[data-testid="stChatMessage"] {
  padding: 0.35rem 0.15rem !important;
}
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p {
  line-height: 1.65 !important;
  font-size: 1.02rem !important;
  color: #1f2937 !important;
}
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] ol,
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] ul {
  line-height: 1.7 !important;
  padding-left: 1.25rem !important;
}
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] li {
  margin: 0.35rem 0 !important;
}
[data-testid="stChatMessage"] [data-testid="stCaptionContainer"] {
  opacity: 0.65 !important;
  font-size: 0.78rem !important;
}
[data-testid="stChatInput"] {
  border: 1px solid #e5e7eb !important;
  border-radius: 16px !important;
  background-color: #ffffff !important;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06) !important;
  max-width: 820px !important;
  margin-left: auto !important;
  margin-right: auto !important;
}
[data-testid="stChatInput"] textarea {
  color: #1f2937 !important;
  font-weight: 450 !important;
  background-color: #ffffff !important;
}
[data-testid="stChatInput"] textarea::placeholder {
  color: #9ca3af !important;
  font-weight: 450 !important;
}
</style>
""",
    unsafe_allow_html=True,
)

_USER_AVATAR = "👤"
_ASSISTANT_AVATAR = AURIX_LOGO_URL


@st.cache_resource(show_spinner=False)
def _aurix_core(_cache_token: str):
    """Warm aurix_core + catalog. Cache token busts on .env/core mtime — no importlib.reload."""
    import aurix_core
    from catalog_runtime import bootstrap_catalog

    try:
        bootstrap_catalog()
    except Exception:  # noqa: BLE001
        pass
    return aurix_core


_cache_tok = _aurix_cache_token()
if st.session_state.get("_aurix_cache_token") != _cache_tok:
    st.session_state["_aurix_cache_token"] = _cache_tok

if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "chat_sessions" not in st.session_state:
    st.session_state.chat_sessions = []

def _start_background_core_warm(cache_token: str) -> None:
    """Warm the configured backend once, off the Streamlit UI thread."""
    warm_state = st.session_state["_AURIX_WARM_STATE"]
    warm_done = warm_state["done"]
    if st.session_state.get("_AURIX_BG_WARM_BACKEND") != _WARM_BACKEND:
        st.session_state["_AURIX_BG_WARM_BACKEND"] = _WARM_BACKEND
        st.session_state["_AURIX_BG_WARM_STARTED"] = False
    if st.session_state.get("_AURIX_BG_WARM_STARTED"):
        return
    st.session_state["_AURIX_BG_WARM_STARTED"] = True

    def _warm() -> None:
        global _CORE_WARM_ERROR
        from API_unified import AURIX_EAGER_WARM, AURIX_V2, AURIX_WARM_TIMEOUT_S

        if not AURIX_EAGER_WARM:
            warm_done.set()
            return
        done = threading.Event()

        def _do() -> None:
            global _CORE_WARM_ERROR
            try:
                if AURIX_V2:
                    from aurix.pipeline import warm_runtime

                    with _CORE_LOCK:
                        warm_runtime()
                    _set_warm_error(None, warm_state)
                else:
                    _warm_core_once()
            except Exception as exc:  # noqa: BLE001
                _set_warm_error(f"{type(exc).__name__}: {exc}", warm_state)
            finally:
                done.set()

        t = threading.Thread(target=_do, daemon=True, name="aurix-core-warm-do")
        t.start()
        if not done.wait(timeout=float(AURIX_WARM_TIMEOUT_S)):
            if AURIX_V2 or _CORE_MOD is None:
                _set_warm_error(
                    f"Backend warm timed out after {AURIX_WARM_TIMEOUT_S:.0f}s. "
                    "Check backend connectivity, then restart Streamlit.",
                    warm_state,
                )
                try:
                    from jev_trace import trace_stdout

                    trace_stdout(warm_state.get("error"))
                except Exception:  # noqa: BLE001
                    pass
            warm_done.set()
        else:
            warm_done.set()
        try:
            if not AURIX_V2 and _CORE_MOD is not None:
                _aurix_core(cache_token)
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(
        target=_warm, daemon=True, name="aurix-core-warm"
    ).start()


def _warm_status_label() -> str:
    warm_error = (
        _WARM_STATE.get("error") if AURIX_V2 else _CORE_WARM_ERROR
    )
    if _CORE_WARM_DONE.is_set():
        if AURIX_V2 and not warm_error:
            return "Ready"
        if _CORE_MOD is not None and not warm_error:
            return "Ready"
        if warm_error:
            return "Warm failed"
        return "Warm incomplete"
    return "Warming…"


@st.fragment(run_every=0.5)
def _render_backend_status() -> None:
    if AURIX_V2:
        _ensure_v2_runtime_warm()
    st.caption(f"Backend: {_warm_status_label()}")
    if _CORE_WARM_DONE.is_set():
        st.rerun(scope="app")


@st.fragment(run_every=0.15)
def _render_active_pipeline_job(pending_q: str) -> None:
    from progress_ui import (
        STAGE_CONNECTING,
        STAGE_UNDERSTANDING,
        USER_PROGRESS_LABELS,
    )

    if st.session_state.get("_pipeline_fragment_unmounting"):
        return
    if _assistant_reply_exists_for(pending_q):
        return
    if AURIX_V2:
        _ensure_v2_runtime_warm()
    warm_error = _WARM_STATE.get("error") if AURIX_V2 else _CORE_WARM_ERROR
    if warm_error and _CORE_MOD is None:
        err_out = _warm_error_response(f"Backend warm failed: {warm_error}")
        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": _assistant_text_from_output(err_out),
                "output": err_out,
            }
        )
        _append_chat_turn(pending_q, err_out)
        _clear_pipeline_job()
        st.session_state["_pipeline_fragment_unmounting"] = True
        st.rerun(scope="app")
        return

    thinking_label = USER_PROGRESS_LABELS.get(STAGE_UNDERSTANDING, "Thinking...")
    connect_label = USER_PROGRESS_LABELS.get(
        STAGE_CONNECTING, "Connecting to your data…"
    )
    prior = st.session_state.get("_pipeline_job")
    status_label = (
        str(prior.get("status") or thinking_label)
        if isinstance(prior, dict)
        else thinking_label
    )

    def _status_from_event(ev: dict, job_ref: dict) -> None:
        if ev.get("kind") != "progress":
            return
        label = USER_PROGRESS_LABELS.get(str(ev.get("stage") or ""))
        if label:
            job_ref["status"] = label

    with st.chat_message("assistant", avatar=_ASSISTANT_AVATAR):
        if not _CORE_WARM_DONE.is_set():
            with st.status(connect_label, expanded=True, state="running"):
                st.caption("Warming backend (one-time)…")
            return
        with st.status(status_label, expanded=True) as run_status:
            st.caption("Working on your question…")
            existing_pick = (
                prior.get("dataset_pick")
                if isinstance(prior, dict) and prior.get("question") == pending_q
                else None
            )
            job = _ensure_pipeline_job(pending_q, dataset_pick=existing_pick)
            if not job.get("status"):
                job["status"] = thinking_label
            fresh_output = _poll_pipeline_job(
                job,
                on_progress=lambda ev: _status_from_event(ev, job),
            )
            if fresh_output is None:
                run_status.update(
                    label=str(job.get("status") or status_label),
                    state="running",
                )
                return
            run_status.update(label="Complete", state="complete", expanded=False)

    assistant_text = _assistant_text_from_output(fresh_output)
    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": assistant_text,
            "output": fresh_output,
        }
    )
    _append_chat_turn(pending_q, fresh_output)
    st.session_state["_pipeline_fragment_unmounting"] = True
    _clear_pipeline_job()
    st.rerun(scope="app")


with st.sidebar:
    st.image(AURIX_LOGO_URL, width=48)
    st.markdown("**AURIX**")
    if _CORE_WARM_DONE.is_set():
        st.caption(f"Backend: {_warm_status_label()}")
    else:
        _render_backend_status()
    if st.button("➕ New Chat", use_container_width=True):
        _clear_chat_session()
        st.rerun()
    if st.button("🔄 Refresh Data", use_container_width=True):
        try:
            if AURIX_V2:
                from aurix.pipeline import clear_pipeline_cache

                clear_pipeline_cache()
            else:
                core_ref = _aurix_core(_aurix_cache_token())
                core_ref.clear_answer_cache()
                from cache_manager import purge_disk_cache

                purge_disk_cache()
            st.toast("Cache cleared — next answers use fresh database data.")
        except Exception:  # noqa: BLE001
            st.toast("Could not refresh cache.")
        st.rerun()
    st.divider()
    st.caption("Chat history")
    if st.session_state.messages:
        st.markdown(f"• {_chat_title_from_messages()}")
    else:
        st.markdown("_No messages yet_")

st.markdown(
    "### AURIX — Unified Retrieval & Intelligence",
)

if prompt := st.chat_input("Ask about your data…", key="aurix_chat_input"):
    st.session_state.pop("_pipeline_fragment_unmounting", None)
    st.session_state.messages.append({"role": "user", "content": prompt})
    if AURIX_V2 and _CORE_WARM_DONE.is_set() and not _WARM_STATE.get("error"):
        _ensure_pipeline_job(prompt)

# The legacy backend retains its background warm path. V2 shares process-wide warm state.
if not AURIX_V2:
    _start_background_core_warm(_cache_tok)

_last_user_q = ""
for _msg_idx, message in enumerate(st.session_state.messages):
    role = str(message.get("role") or "assistant")
    if role == "user":
        _last_user_q = _ui_text(message.get("content"))
    avatar = _USER_AVATAR if role == "user" else _ASSISTANT_AVATAR
    with st.chat_message(role, avatar=avatar):
        if role == "assistant" and message.get("output"):
            _render_assistant_body(
                message["output"],
                msg_idx=_msg_idx,
                question=_last_user_q,
            )
        else:
            from ui_sanitize import sanitize_user_visible

            st.markdown(sanitize_user_visible(_ui_text(message.get("content"))))
            if message.get("dataset_selection"):
                st.caption(
                    f"Selected: {sanitize_user_visible(_ui_text(message['dataset_selection']))}"
                )

pending_q = _pending_user_question()
if pending_q and not _assistant_reply_exists_for(pending_q):
    # Do not start the pipeline until always-warm finished (avoids dual cold imports).
    try:
        _render_active_pipeline_job(pending_q)
    except Exception:  # noqa: BLE001
        import traceback

        _clear_pipeline_job()
        try:
            from jev_trace import trace_stdout

            trace_stdout(traceback.format_exc()[-2000:])
        except Exception:  # noqa: BLE001
            pass
        st.error(
            "I encountered an unexpected issue while processing this. Please try again."
        )
        st.stop()

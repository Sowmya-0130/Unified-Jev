"""Code pipeline orchestrator (A1): explicit state machine, one LLM turn per writer agent."""
from __future__ import annotations

import json
from typing import Any, Callable

from agent_runner import agent_llm_turn
from pipeline_response import build_response
from request_context import RequestContext, _MessagesProxy


def _proxy(ctx: RequestContext) -> _MessagesProxy:
    return _MessagesProxy(ctx)


def _attach_transcript(resp: dict, ctx: RequestContext) -> dict:
    out = dict(resp)
    out["_pipeline_transcript"] = list(ctx.transcript)
    try:
        from question_clarify import apply_clarification_to_response

        out = apply_clarification_to_response(out, ctx)
    except Exception:  # noqa: BLE001
        pass
    return out


def _s4_label(route: str | None) -> str:
    r = (route or "SQL-based").strip()
    if r.lower().startswith("semantic"):
        return "Semantic-based"
    return "SQL-based"


def _schema_repair_prompt(
    schema: str,
    question: str,
    sg_out: str,
    sql_out: str,
    reason: str,
    *,
    extracted_entities: list[str] | None = None,
    grounding_block: str = "",
) -> str:
    from sql_generator_prompt import build_guided_repair_prompt
    from sql_time_repair import enrich_validation_repair_reason

    reason = enrich_validation_repair_reason(reason, sql_out, question)
    guided = build_guided_repair_prompt(
        reason=reason,
        schema_ddl=schema,
        user_question=question,
        extracted_entities=extracted_entities,
        rejected_sql=sql_out or sg_out,
        grounding_block=grounding_block,
    )
    if "empty" in reason.lower() or "no sql_query" in reason.lower():
        guided += (
            "\nYour last reply was empty or missing sql_query. "
            'Respond with ONLY JSON: {"sql_query": "SELECT ..."} using tables/columns from the schema.\n'
        )
    return guided


def _finish_sql_honest_template(
    ctx: RequestContext,
    *,
    finish: Callable[..., dict],
    question: str,
) -> dict:
    from pipeline_exits import apply_exit_fields, trace_exit

    searched = list(ctx.extra.get("searched_tables") or [])
    _exit_ctx = {"searched_tables": searched} if searched else {}
    trace_exit(
        "pipeline_sql_honest_template",
        question=question,
        context=_exit_ctx or None,
    )
    base = build_response(
        apply_exit_fields(
            "pipeline_sql_honest_template",
            question=question,
            context=_exit_ctx or None,
        ),
        ctx.transcript,
        analysis_type="SQL-based",
    )
    if searched:
        base["searched_tables"] = searched
    sel = str(
        (getattr(ctx, "extra", {}) or {}).get("selected_table")
        or ""
    ).strip()
    if not sel:
        try:
            # Best-effort from last sql_ctx if attached on ctx
            pass
        except Exception:  # noqa: BLE001
            pass
    return finish(_attach_transcript(base, ctx), termination_reason="pipeline_sql_honest_template")


def run_sql_path(ctx: RequestContext, *, finish: Callable[..., dict]) -> dict:
    import aurix_core as core
    from API_unified import (
        JEV_S7_SQL_RESULT_ENABLED,
        JEV_S9_EVAL_ENABLED,
        JEV_SHADOW_MODE,
        SCHEMA_LINK_TOP_K,
        SQL_MAX_GENERATION_ATTEMPTS,
        SQL_MAX_REPAIR_ROUNDS,
    )
    from network_wall import AgentTurnTimeout
    from gate_inputs import latest_sql_tool_result, s7_input
    from jev_client import s7_resolve
    from jev_trace import event as _jev_event, jev_timed, log_gate_decision, record_termination
    from request_state import bump_validation_repair, take_validation_repairs
    from routing_s4 import append_synthetic_routing, S4Preflight
    from sql_execute_step import (
        append_sql_tool_message,
        parse_sql_generator_query,
        run_validated_sql,
        validation_error_body,
    )
    from sql_tool_outcome import (
        is_safety_blocked_body,
        is_validation_error_body,
        s7_indicates_validation,
        user_message_for_failed_pipeline,
        validation_repair_reason,
    )

    gc = _proxy(ctx)
    from context_manager import ContextManager
    from question_sql_normalize import normalize_question_for_sql
    from request_state import prestaged_schema_block
    from sql_catalog import get_catalog_readonly
    sql_question = normalize_question_for_sql(ctx.question)
    ctx.extra["sql_question_normalized"] = sql_question
    cat = get_catalog_readonly()
    try:
        sql_ctx = ContextManager.build(
            sql_question,
            catalog=cat,
            top_k=max(1, min(int(SCHEMA_LINK_TOP_K), 2)),
            chat_history=list(ctx.extra.get("chat_history") or []),
        )
    except Exception:  # noqa: BLE001
        sql_ctx = ContextManager(
            user_question=sql_question,
            schema_ddl=prestaged_schema_block() or "",
            catalog_context=prestaged_schema_block() or "",
            chat_history=list(ctx.extra.get("chat_history") or []),
        )
    ctx.extra["context_manager"] = sql_ctx

    from jev_trace import emit_user_progress, trace_stdout
    from progress_ui import STAGE_DATABASE

    emit_user_progress(STAGE_DATABASE)

    # --- Agent 1: Entity Extractor ---
    from entity_extractor import run_entity_extractor

    run_entity_extractor(sql_ctx)
    entities = list(sql_ctx.extracted_entities)

    # Live entity-hit probes → Architect prompt (no hardcoded tables).
    from schema_linker import attach_entity_hit_hints, run_data_architect

    try:
        attach_entity_hit_hints(sql_ctx, catalog=cat)
    except Exception:  # noqa: BLE001
        pass
    # Cycle 74: soft brands / corrections may have updated entities — refresh.
    entities = list(getattr(sql_ctx, "extracted_entities", None) or [])
    ctx.extra["entity_hit_tables"] = list(
        getattr(sql_ctx, "entity_hit_tables", None) or []
    )
    ctx.extra["soft_brand_ungrounded"] = list(
        getattr(sql_ctx, "soft_brand_ungrounded", None) or []
    )
    ctx.extra["entity_table_candidates"] = list(
        getattr(sql_ctx, "entity_table_candidates", None) or []
    )
    ctx.extra["entity_probe_reason"] = str(
        getattr(sql_ctx, "entity_probe_reason", "") or ""
    )
    # Case/typo clarifications for any entity (region, product, category, …)
    ctx.extra["entity_corrections"] = list(
        getattr(sql_ctx, "entity_corrections", None) or []
    )
    ctx.extra["clarified_question"] = str(
        getattr(sql_ctx, "clarified_question", "") or ""
    )

    schema = (
        getattr(sql_ctx, "catalog_context", "")
        or sql_ctx.schema_ddl
        or (prestaged_schema_block() or "")
    )
    if schema and not sql_ctx.schema_ddl:
        sql_ctx.schema_ddl = schema
    grounding = str(getattr(sql_ctx, "grounding_block", "") or "")
    catalog_ctx = str(getattr(sql_ctx, "catalog_context", "") or schema)

    pre = S4Preflight(handled=False, route=ctx.analysis_type or "SQL-based", next_agent="Sql_Generator", jev={})
    append_synthetic_routing(gc, ctx.question, pre)

    trace_stdout(
        f"SQL path: specialists ready (tables={sql_ctx.linked_table_count}, "
        f"entities={sql_ctx.entities_csv()})"
    )

    # --- Agent 2: Data Architect (table + SQL) ---
    # Cycle 91: global agg + no entities → single canonical table pin (no COUNT fanout).
    # Cycle 86: product-amount + no_hits → prefetch Samples and pin sample-hit
    # table *before* first Architect (avoids Intellitag miss → broken rebind path).
    _pre_arch_pin = ""
    try:
        from question_shape import question_wants_global_aggregate
        from schema_linker import (
            GLOBAL_AGG_PIN_PROMPT,
            expand_shape_candidates_from_catalog,
            pick_global_agg_canonical_table,
            prefer_sample_hit_candidate,
            prefetch_candidate_samples,
            question_wants_product_amount,
        )
        from schema_grounding import fuzzy_match_sample
        from question_clarify import rewrite_question_with_corrections

        _pr0 = str(getattr(sql_ctx, "entity_probe_reason", "") or "")
        if (
            question_wants_global_aggregate(ctx.question)
            and (not entities or _pr0 == "no_entities")
        ):
            _g_existing = list(
                getattr(sql_ctx, "entity_table_candidates", None)
                or ctx.extra.get("entity_table_candidates")
                or []
            )
            _g_pin = pick_global_agg_canonical_table(
                ctx.question, cat, existing=_g_existing
            )
            if _g_pin:
                _pre_arch_pin = _g_pin
                ctx.extra["global_agg_pin"] = _g_pin
                sql_ctx.selected_table = _g_pin
                ctx.extra["selected_table"] = _g_pin
                sql_ctx.entity_table_candidates = [_g_pin] + [
                    c
                    for c in _g_existing
                    if c
                    and c.lower().replace(" ", "")
                    != _g_pin.lower().replace(" ", "")
                ]
                ctx.extra["entity_table_candidates"] = list(
                    sql_ctx.entity_table_candidates
                )
                trace_stdout(f"Global-agg single-table pin → {_g_pin}")
                arch = run_data_architect(
                    sql_ctx,
                    repair_instruction=(
                        f"Use exactly {_g_pin} as selected_table. "
                        f"{GLOBAL_AGG_PIN_PROMPT} "
                        "Output JSON with selected_table and sql against that one table only."
                    ),
                )
            else:
                arch = run_data_architect(sql_ctx)
        elif (
            _pr0 == "no_hits_in_candidates"
            and question_wants_product_amount(ctx.question)
            and entities
        ):
            _c0 = list(
                getattr(sql_ctx, "entity_table_candidates", None)
                or ctx.extra.get("entity_table_candidates")
                or []
            )
            _c0 = expand_shape_candidates_from_catalog(
                ctx.question, cat, existing=_c0, k=10
            )
            _samp0 = getattr(sql_ctx, "categorical_samples", None) or ctx.extra.get(
                "categorical_samples"
            )
            if not isinstance(_samp0, dict):
                _samp0 = {}
            else:
                _samp0 = dict(_samp0)
            _samp0 = prefetch_candidate_samples(
                _c0, cat, samples_map=_samp0, max_tables=6
            )
            sql_ctx.categorical_samples = _samp0
            ctx.extra["categorical_samples"] = _samp0
            _pin, _ = prefer_sample_hit_candidate(
                ctx.question,
                _c0,
                entities=entities,
                samples_map=_samp0,
                catalog=cat,
            )
            if _pin:
                _pre_arch_pin = _pin
                sql_ctx.entity_table_candidates = list(_c0)
                ctx.extra["entity_table_candidates"] = list(_c0)
                # Lock entity spelling from Samples (e.g. Gloves → Gloves® / Kevlar®).
                _corr0: list[tuple[str, str]] = []
                _cols0 = _samp0.get(_pin) or {}
                _vals0: list[str] = []
                for _vl in _cols0.values():
                    _vals0.extend(
                        str(v).strip() for v in (_vl or []) if str(v).strip()
                    )
                for _e in entities:
                    _m = fuzzy_match_sample(str(_e), _vals0) if _vals0 else None
                    if _m and _m != _e:
                        _corr0.append((_e, _m))
                if _corr0:
                    ctx.extra["entity_corrections"] = _corr0
                    sql_ctx.entity_corrections = _corr0
                    _clar = rewrite_question_with_corrections(ctx.question, _corr0)
                    if _clar:
                        ctx.extra["clarified_question"] = _clar
                        sql_ctx.clarified_question = _clar
                _spell = ", ".join(f"{a}→{b}" for a, b in _corr0) if _corr0 else ""
                trace_stdout(
                    f"Pre-Architect sample-hit pin → {_pin}"
                    + (f" ({_spell})" if _spell else "")
                )
                arch = run_data_architect(
                    sql_ctx,
                    repair_instruction=(
                        f"Entity probes reported no_hits but Samples fuzzy-match "
                        f"this product on {_pin}. Use exactly {_pin} as selected_table. "
                        + (
                            f"Filter literals must use Sample spelling: {_spell}. "
                            if _spell
                            else ""
                        )
                        + "Do not filter multi-word product names against ID/SKU/code columns. "
                        "Output JSON with selected_table and sql."
                    ),
                )
            else:
                arch = run_data_architect(sql_ctx)
        else:
            arch = run_data_architect(sql_ctx)
    except Exception as _pin_exc:  # noqa: BLE001
        try:
            trace_stdout(
                f"Pre-Architect sample-hit pin skipped ({type(_pin_exc).__name__})"
            )
        except Exception:  # noqa: BLE001
            pass
        arch = run_data_architect(sql_ctx)
    if arch.get("timeout"):
        return _finish_sql_honest_template(ctx, finish=finish, question=ctx.question)

    _cands = list(
        getattr(sql_ctx, "entity_table_candidates", None)
        or ctx.extra.get("entity_table_candidates")
        or []
    )
    _hits = list(
        getattr(sql_ctx, "entity_hit_tables", None)
        or ctx.extra.get("entity_hit_tables")
        or []
    )
    _probe_reason = str(
        getattr(sql_ctx, "entity_probe_reason", None)
        or ctx.extra.get("entity_probe_reason")
        or ""
    )
    # Cycle 77: hard entity_not_found ONLY when no candidates left to try.
    # `no_hits_in_candidates` ≠ proved absent (often wrong probe cols / categorical
    # filters like gender) — soften + pin when candidates exist.
    if sql_ctx.entity_not_found or arch.get("entity_not_found"):
        if not _cands:
            entity_label = (
                " and ".join(entities[:3]) if entities else "the requested item"
            )
            from pipeline_exits import apply_exit_fields, trace_exit

            trace_stdout("Entity not found in any table")
            trace_exit(
                "pipeline_sql_entity_not_found",
                question=ctx.question,
                context={"entity": entity_label},
            )
            base = build_response(
                apply_exit_fields(
                    "pipeline_sql_entity_not_found",
                    question=ctx.question,
                    context={"entity": entity_label},
                ),
                ctx.transcript,
                analysis_type=ctx.analysis_type or "SQL-based",
            )
            return finish(
                _attach_transcript(base, ctx),
                termination_reason="pipeline_sql_entity_not_found",
            )
        # Candidates exist — soften (shape-aware pin), including no_hits_in_candidates.
        sql_ctx.entity_not_found = False
        from schema_linker import (
            expand_shape_candidates_from_catalog,
            pick_shape_aware_candidate,
            question_has_strong_shape,
        )

        # Cycle 84: expand probe shortlist with catalog shape-fit tables first.
        _cands = expand_shape_candidates_from_catalog(
            ctx.question, cat, existing=_cands, k=10
        )
        sql_ctx.entity_table_candidates = list(_cands)
        ctx.extra["entity_table_candidates"] = list(_cands)
        prefer, shape_cols = pick_shape_aware_candidate(
            ctx.question, _cands, catalog=cat
        )
        # Cycle 84: NEVER force shortlist[0] when shape gate returns empty.
        if not prefer:
            shape_hint = ", ".join(_cands[:8]) if _cands else "(full catalog)"
            trace_stdout(
                "Entity_not_found softened — no shape-fit pin; "
                "ungrounded Architect with catalog shape expand, "
                f"probe_reason={_probe_reason or '-'}"
            )
            arch = run_data_architect(
                sql_ctx,
                repair_instruction=(
                    "Entity probe shortlist had no shape-fit table for this question. "
                    f"Prefer tables whose columns match the question (candidates: {shape_hint}). "
                    "Pick metric + dimension columns from the catalog — do not use "
                    "unrelated product/price tables when the question is about other measures. "
                    "Output JSON with selected_table and sql."
                ),
            )
            prefer = ""
        if prefer:
            trace_stdout(
                f"Entity_not_found softened → pin candidate {prefer}"
                + (f" (shape_cols={','.join(shape_cols[:4])})" if shape_cols else "")
                + (f" (probe_reason={_probe_reason})" if _probe_reason else "")
            )
            arch = run_data_architect(
                sql_ctx,
                repair_instruction=(
                    f"Use exactly {prefer} as selected_table. "
                    f"Prefer CANDIDATE TABLES: {', '.join(_cands[:8])}. "
                    "Output JSON with sql against that table; match question metric "
                    "(SUM/revenue/amount) — do not substitute COUNT unless asked."
                ),
            )

    # Cycle 78: ungrounded — NEVER hard-repair/pin Architect back into a bad
    # SCHEMA_CANDIDATE_TOP_K shortlist (that undid Orders→retail.Products). Soft-merge
    # Architect's table into candidates instead. Grounded prefer-hits stays elsewhere.
    if entities and not _hits and _cands:
        from schema_linker import normalize_bracketed_table, table_in_allowlist

        selected = str(getattr(sql_ctx, "selected_table", "") or "")
        if selected and not table_in_allowlist(selected, _cands):
            sel_n = normalize_bracketed_table(selected)
            merged = [selected] + [
                c
                for c in _cands
                if normalize_bracketed_table(c) != sel_n
            ]
            sql_ctx.entity_table_candidates = merged
            ctx.extra["entity_table_candidates"] = merged
            _cands = merged
            ctx.extra["allowlist_soft_merge"] = True
            # Keep legacy flag name so older tests/hooks still see the path exists,
            # but never rewrite Architect SQL when ungrounded.
            ctx.extra["allowlist_repair_used"] = "soft_merge"
            trace_stdout(
                f"Allowlist soft-merge (ungrounded) → kept Architect {selected}; "
                "no hard repair/pin"
            )

    # Cycle 84: if Architect kept a weak-shape table under a strong-shape question,
    # one soft re-pin to the best catalog shape candidate (no table-name hardcodes).
    try:
        from schema_linker import question_has_strong_shape as _q_strong_shape
    except Exception:  # noqa: BLE001
        def _q_strong_shape(_q: str) -> bool:  # type: ignore
            return False
    if (
        not ctx.extra.get("shape_repin_used")
        and _q_strong_shape(ctx.question)
        and str(getattr(sql_ctx, "selected_table", "") or "").strip()
    ):
        try:
            from schema_linker import (
                catalog_shape_score,
                expand_shape_candidates_from_catalog,
                normalize_bracketed_table,
                pick_shape_aware_candidate,
            )

            selected = str(sql_ctx.selected_table or "").strip()
            expanded = expand_shape_candidates_from_catalog(
                ctx.question, cat, existing=_cands, k=12
            )
            best, best_cols = pick_shape_aware_candidate(
                ctx.question, expanded, catalog=cat
            )
            if best and normalize_bracketed_table(best) != normalize_bracketed_table(
                selected
            ):
                def _score_br(br: str) -> int:
                    parsed = None
                    import re as _re

                    m = _re.match(r"\[([^\]]+)\]\.\[([^\]]+)\]", br or "")
                    if not m:
                        return 0
                    sch, tbl = cat.resolve_table_key(m.group(1), m.group(2))
                    cols = {c.lower() for c in (cat.columns(sch, tbl) or [])}
                    return catalog_shape_score(
                        ctx.question, cols, name_l=f"{sch} {tbl}".lower()
                    )

                if _score_br(best) >= _score_br(selected) + 3:
                    ctx.extra["shape_repin_used"] = True
                    trace_stdout(
                        f"Shape soft-repin → {best} (was {selected}; "
                        f"cols={','.join((best_cols or [])[:4])})"
                    )
                    arch = run_data_architect(
                        sql_ctx,
                        repair_instruction=(
                            f"Prefer table {best} — its columns better match the "
                            f"question shape than {selected}. "
                            f"Candidates: {', '.join(expanded[:8])}. "
                            "Output JSON with selected_table and sql."
                        ),
                    )
                    _cands = expanded
                    sql_ctx.entity_table_candidates = expanded
                    ctx.extra["entity_table_candidates"] = expanded
        except Exception:  # noqa: BLE001
            pass

    sg_out = str(arch.get("raw") or "")
    if sg_out:
        ctx.append("Sql_Generator", sg_out)
    _q = str(sql_ctx.generated_sql or "").strip() or parse_sql_generator_query(sg_out)

    def _collapse_global_agg_fanout(sql_text: str) -> str:
        """Cycle 91: reject multi-table COUNT/SUM fanout for global aggregates."""
        pin = str(ctx.extra.get("global_agg_pin") or "").strip()
        if not pin or not (sql_text or "").strip():
            return sql_text
        try:
            from schema_linker import (
                rewrite_global_agg_to_single_table,
                sql_is_multi_table_aggregate_fanout,
            )

            if not sql_is_multi_table_aggregate_fanout(sql_text):
                return sql_text
            fixed = rewrite_global_agg_to_single_table(
                sql_text, pin, ctx.question
            )
            if fixed and fixed.strip() != sql_text.strip():
                trace_stdout(
                    f"Global-agg fanout collapsed → single table {pin}"
                )
                return fixed
        except Exception:  # noqa: BLE001
            pass
        return sql_text

    _q = _collapse_global_agg_fanout(_q)

    for _round in range(SQL_MAX_GENERATION_ATTEMPTS):
        if not (_q or "").strip():
            # One extract / architect retry when first turn had no SQL.
            from request_state import mark_sql_extract_repair_used, sql_extract_repair_used

            if not sql_extract_repair_used():
                mark_sql_extract_repair_used()
                arch = run_data_architect(
                    sql_ctx,
                    repair_instruction="Output ONLY valid JSON with selected_table and sql.",
                )
                sg_out = str(arch.get("raw") or "")
                if sg_out:
                    ctx.append("Sql_Generator", sg_out)
                _q = str(sql_ctx.generated_sql or "").strip() or parse_sql_generator_query(sg_out)
                _q = _collapse_global_agg_fanout(_q)
                if not _q:
                    continue
            else:
                continue
        if _q:
            _q = _collapse_global_agg_fanout(_q)
            trace_stdout(f"Generated SQL:\n{_q}")
            sql_ctx.generated_sql = _q
        _to_run, _ = run_validated_sql(_q, question=sql_question)
        if _to_run:
            from API_unified import SQL_INTENT_JUDGE_ENABLED

            if SQL_INTENT_JUDGE_ENABLED:
                from intent_judge import format_intent_repair_prompt, judge_sql_intent
                from request_state import intent_judge_retry_used, mark_intent_judge_retry_used

                # --- Agent 3: Data Auditor ---
                verdict = judge_sql_intent(
                    sql_question,
                    _to_run,
                    schema,
                    extracted_entities=entities,
                    entity_hit_tables=list(
                        getattr(sql_ctx, "entity_hit_tables", None)
                        or ctx.extra.get("entity_hit_tables")
                        or []
                    ),
                    entity_table_candidates=list(
                        getattr(sql_ctx, "entity_table_candidates", None)
                        or ctx.extra.get("entity_table_candidates")
                        or []
                    ),
                    skip_where_entities=list(
                        getattr(sql_ctx, "soft_brand_ungrounded", None)
                        or ctx.extra.get("soft_brand_ungrounded")
                        or []
                    ),
                    entity_corrections=list(
                        ctx.extra.get("entity_corrections") or []
                    ),
                )
                if verdict.get("is_intent_match") is False:
                    trace_stdout(
                        "Data Auditor: mismatch — "
                        f"{str(verdict.get('explanation') or '')[:200]}"
                    )
                    if not intent_judge_retry_used():
                        mark_intent_judge_retry_used()
                        reason = format_intent_repair_prompt(verdict, _to_run)
                        sql_ctx.fix_instruction = reason
                        trace_stdout(
                            f"Feedback bus → Data Architect repair (one-shot): {reason[:180]}"
                        )
                        arch = run_data_architect(sql_ctx, repair_instruction=reason)
                        sg_out = str(arch.get("raw") or "")
                        if sg_out:
                            ctx.append("Sql_Generator", sg_out)
                        _q = (
                            str(sql_ctx.generated_sql or "").strip()
                            or parse_sql_generator_query(sg_out)
                            or ""
                        )
                        if _q:
                            trace_stdout(f"Repaired SQL:\n{_q}")
                        continue
                    return _finish_sql_honest_template(
                        ctx, finish=finish, question=ctx.question
                    )
        if _to_run:
            body = core.db_execute_query(query=_to_run, db_name="SQL")
        else:
            from sql_repair_recovery import try_time_window_zero_from_generator_sql

            _mrc = try_time_window_zero_from_generator_sql(gc)
            if _mrc == 0 and core._emit_template_insight(gc, "[]"):
                record_termination("sql_validation_recovery_empty", attempts=0)
                base = build_response({}, ctx.transcript, analysis_type="SQL-based")
                return finish(_attach_transcript(base, ctx), termination_reason="pipeline_sql_template")
            body = validation_error_body(_q, question=sql_question)

        append_sql_tool_message(gc, body)
        trace_stdout(
            f"SQL path: round {_round} Sql_tool "
            f"({'executed' if _to_run else 'validation-only'})"
        )
        _jev_event("agent", name="Sql_tool")
        from jev_trace import mark_agent_transition

        mark_agent_transition(core.Sql_tool)

        _sql_out, _idx = latest_sql_tool_result(ctx.transcript)

        def _validation_repair(reason: str) -> dict | str:
            """'continue' | 'break' | finished response dict."""
            nonlocal sg_out
            bump_validation_repair()
            if take_validation_repairs() >= SQL_MAX_REPAIR_ROUNDS:
                from sql_repair_recovery import try_time_window_zero_from_generator_sql

                _mrc = try_time_window_zero_from_generator_sql(gc)
                if _mrc == 0 and core._emit_template_insight(gc, "[]"):
                    record_termination("sql_validation_recovery_empty", attempts=take_validation_repairs())
                    base = build_response({}, ctx.transcript, analysis_type="SQL-based")
                    return finish(_attach_transcript(base, ctx), termination_reason="pipeline_sql_template")
                return "honest"
            try:
                sg_out = agent_llm_turn(
                    core.Sql_Generator,
                    _schema_repair_prompt(
                        schema,
                        sql_question,
                        sg_out,
                        _sql_out,
                        reason,
                        extracted_entities=entities,
                        grounding_block=grounding,
                    ),
                    sender=core.user_proxy,
                )
            except AgentTurnTimeout:
                return "honest"
            ctx.append("Sql_Generator", sg_out)
            return "continue"

        def _rebind_q_from_sg(source: str) -> bool:
            """Cycle 73: overwrite stale _q / generated_sql from repair output."""
            nonlocal _q, sg_out
            # Only trust freshly produced sg_out — never fall back to stale generated_sql.
            new_sql = parse_sql_generator_query(str(sg_out or ""))
            if not (new_sql or "").strip():
                # Raw may already be plain SQL.
                raw = str(sg_out or "").strip()
                if raw.upper().startswith(("SELECT", "WITH")):
                    new_sql = raw
            if not (new_sql or "").strip():
                return False
            _q = new_sql.strip()
            sql_ctx.generated_sql = _q
            try:
                trace_stdout(
                    f"Validation repair rebound SQL ({source}, {len(_q)} chars)"
                )
            except Exception:  # noqa: BLE001
                pass
            return True

        def _apply_validation_repair(reason: str) -> dict | None:
            out = _validation_repair(reason)
            if isinstance(out, dict):
                return out
            if out == "continue":
                if not _rebind_q_from_sg("llm"):
                    # 0-char / unparseable — don't burn another blind turn.
                    return _finish_sql_honest_template(
                        ctx, finish=finish, question=ctx.question
                    )
                return None
            if out == "honest":
                return _finish_sql_honest_template(ctx, finish=finish, question=ctx.question)
            return {}  # break sentinel

        if is_safety_blocked_body(_sql_out):
            from sql_tool_outcome import log_pipeline_failure, user_message_for_failed_pipeline

            log_pipeline_failure(
                question=ctx.question,
                last_sql_out=_sql_out,
                termination="safety_gate_sql_blocked",
            )
            from pipeline_exits import apply_exit_fields, trace_exit

            trace_exit(
                "safety_gate_sql_blocked",
                question=ctx.question,
                context={"last_sql_out": _sql_out},
            )
            base = build_response(
                apply_exit_fields(
                    "safety_gate_sql_blocked",
                    question=ctx.question,
                    context={"last_sql_out": _sql_out},
                ),
                ctx.transcript,
                analysis_type="SQL-based",
            )
            return finish(_attach_transcript(base, ctx), termination_reason="safety_gate_sql_blocked")
        from sql_tool_outcome import is_db_schema_mismatch_body, is_numeric_cast_error_body

        if _to_run and is_db_schema_mismatch_body(_sql_out or ""):
            from request_state import mark_schema_critique_repair_used, schema_critique_repair_used
            from sql_validation_critique import build_schema_mismatch_critique, format_critique_repair_prompt

            critique = build_schema_mismatch_critique(_sql_out or "")
            trace_stdout(f"Critique: {critique['error']}. Instructing Repair.")
            if not schema_critique_repair_used():
                mark_schema_critique_repair_used()
                reason = format_critique_repair_prompt(critique)
                _early = _apply_validation_repair(reason)
                if isinstance(_early, dict) and _early:
                    return _early
                if _early is None:
                    continue
                break
            from pipeline_exits import apply_exit_fields, trace_exit

            trace_exit(
                "sql_schema_exhausted",
                question=ctx.question,
                context={"last_sql_out": _sql_out},
            )
            base = build_response(
                apply_exit_fields(
                    "sql_schema_exhausted",
                    question=ctx.question,
                    context={"last_sql_out": _sql_out},
                ),
                ctx.transcript,
                analysis_type="SQL-based",
            )
            return finish(_attach_transcript(base, ctx), termination_reason="sql_schema_exhausted")
        # Cycle 82: ODBC 8117/8114 — TRY_CAST before LLM repair / honest stub.
        if _to_run and is_numeric_cast_error_body(_sql_out or ""):
            if not ctx.extra.get("numeric_try_cast_repair_used"):
                ctx.extra["numeric_try_cast_repair_used"] = True
                from sql_catalog import get_catalog
                from sql_deterministic_repair import patch_generator_sql_deterministic

                patched = patch_generator_sql_deterministic(
                    sg_out, sql_question, _sql_out or "", get_catalog()
                )
                if patched:
                    sg_out = patched
                    trace_stdout(
                        "SQL path: numeric TRY_CAST repair applied, re-executing…"
                    )
                    _rebind_q_from_sg("numeric_try_cast")
                    continue
                # Fallback: patch raw _to_run / _q when generator JSON stale.
                from sql_deterministic_repair import try_patch_numeric_try_cast

                casted = try_patch_numeric_try_cast(str(_to_run or _q or ""))
                if casted:
                    import json as _json

                    sg_out = _json.dumps({"sql_query": casted})
                    trace_stdout(
                        "SQL path: numeric TRY_CAST repair (raw SQL), re-executing…"
                    )
                    _rebind_q_from_sg("numeric_try_cast_raw")
                    continue
            # Already tried TRY_CAST — fall through to LLM critique once.
        if is_validation_error_body(_sql_out):
            from sql_tool_outcome import is_ambiguous_column_error
            from sql_validation_critique import build_validation_critique, format_critique_repair_prompt

            reason = format_critique_repair_prompt(build_validation_critique(_sql_out or ""))
            from sql_catalog import get_catalog
            from sql_deterministic_repair import patch_generator_sql_deterministic

            patched = patch_generator_sql_deterministic(
                sg_out, sql_question, _sql_out, get_catalog()
            )
            if patched:
                sg_out = patched
                trace_stdout("SQL path: deterministic repair applied, re-validating…")
                _rebind_q_from_sg("deterministic")
                continue
            if is_ambiguous_column_error(_sql_out or ""):
                trace_stdout(
                    "SQL path: ambiguous_column — deterministic repair only (no multi LLM retry)"
                )
                from request_state import mark_schema_critique_repair_used, schema_critique_repair_used

                if not schema_critique_repair_used():
                    mark_schema_critique_repair_used()
                    _early = _apply_validation_repair(reason)
                else:
                    from pipeline_exits import apply_exit_fields, trace_exit

                    trace_exit(
                        "sql_schema_exhausted",
                        question=ctx.question,
                        context={"last_sql_out": _sql_out},
                    )
                    base = build_response(
                        apply_exit_fields(
                            "sql_schema_exhausted",
                            question=ctx.question,
                            context={"last_sql_out": _sql_out},
                        ),
                        ctx.transcript,
                        analysis_type="SQL-based",
                    )
                    return finish(
                        _attach_transcript(base, ctx),
                        termination_reason="sql_schema_exhausted",
                    )
            else:
                _early = _apply_validation_repair(reason)
            if isinstance(_early, dict) and _early:
                return _early
            if _early is None:
                continue
            break

        def _run_s7():
            return s7_resolve(_sql_out or "", jev_enabled=JEV_S7_SQL_RESULT_ENABLED)

        _rcheck = jev_timed("S7", _run_s7) if JEV_S7_SQL_RESULT_ENABLED else _run_s7()
        _s7_in = s7_input(_sql_out or "", message_index=_idx)
        if s7_indicates_validation(_rcheck):
            reason = validation_repair_reason(_sql_out)
            from sql_catalog import get_catalog
            from sql_deterministic_repair import patch_generator_sql_deterministic

            patched = patch_generator_sql_deterministic(
                sg_out, sql_question, _sql_out, get_catalog()
            )
            if patched:
                sg_out = patched
                trace_stdout("SQL path: deterministic repair applied (S7), re-validating…")
                _rebind_q_from_sg("deterministic_s7")
                continue
            _early = _apply_validation_repair(reason)
            if isinstance(_early, dict) and _early:
                return _early
            if _early is None:
                continue
            break

        _valid = _rcheck.get("is_valid") is True
        _no_data = bool(_rcheck.get("no_matching_data"))
        try:
            from jev_trace import emit_user_progress
            from progress_ui import STAGE_CHECKING

            emit_user_progress(STAGE_CHECKING)
        except Exception:  # noqa: BLE001
            pass
        log_gate_decision(
            "S7",
            input_summary=_s7_in,
            decision="pass" if _valid else ("no_data" if _no_data else "fail"),
            confidence=_rcheck.get("confidence"),
            action="skip_llm",
            decision_source=_rcheck.get("decision_source") or _rcheck.get("source") or "code",
        )
        if _rcheck.get("is_valid") is None:
            if core._emit_template_insight(gc, _sql_out or ""):
                from jev_trace import emit_user_progress
                from progress_ui import STAGE_SYNTHESIS

                emit_user_progress(STAGE_SYNTHESIS)
                base = build_response({}, ctx.transcript, analysis_type="SQL-based")
                return finish(_attach_transcript(base, ctx), termination_reason="pipeline_sql_template")
            _early = _apply_validation_repair(
                "SQL result shape was inconclusive for S7; return SQL that yields a simple JSON row list."
            )
            if isinstance(_early, dict) and _early:
                return _early
            if _early is None:
                continue
            break
        if _no_data:
            # Cycle 78/E/82/85: Samples fuzzy (TM fold) BEFORE alt-table — always
            # refresh Architect-selected table vocab (probe map may be incomplete).
            if not ctx.extra.get("empty_literal_repair_used") and (_to_run or _q):
                try:
                    from question_clarify import (
                        corrections_from_samples,
                        corrections_from_sql_literals,
                        rewrite_question_with_corrections,
                        rewrite_sql_literals_with_corrections,
                        soft_plural_literal_corrections,
                    )

                    samples = getattr(sql_ctx, "categorical_samples", None) or ctx.extra.get(
                        "categorical_samples"
                    )
                    if not isinstance(samples, dict):
                        samples = {}
                    else:
                        samples = dict(samples)
                    failed_sel = str(
                        getattr(sql_ctx, "selected_table", "") or ""
                    ).strip()
                    # Cycle 85: ALWAYS refresh selected-table vocab (overwrite).
                    # Skip when key already present hid incomplete probe maps (Cycle 85).
                    if failed_sel:
                        try:
                            import re as _re

                            from schema_grounding import fetch_entity_vocab_for_table
                            from sql_catalog import TableRef, get_catalog as _get_cat

                            _cat = cat or _get_cat()
                            m_br = _re.match(
                                r"\[([^\]]+)\]\.\[([^\]]+)\]", failed_sel
                            )
                            if m_br:
                                sch, tbl = _cat.resolve_table_key(
                                    m_br.group(1), m_br.group(2)
                                )
                                if _cat.has_table(sch, tbl):
                                    vocab = fetch_entity_vocab_for_table(
                                        _cat,
                                        TableRef(sch, tbl),
                                        max_vals=40,
                                    )
                                    if vocab:
                                        samples[failed_sel] = vocab
                                        sql_ctx.categorical_samples = samples
                                        ctx.extra["categorical_samples"] = samples
                                        trace_stdout(
                                            f"Empty-result: fetched Samples for {failed_sel} "
                                            f"({sum(len(v) for v in vocab.values())} vals)"
                                        )
                                    else:
                                        trace_stdout(
                                            f"Empty-result: no Samples for {failed_sel} "
                                            "(empty vocab / grounding off)"
                                        )
                            else:
                                trace_stdout(
                                    f"Empty-result: cannot parse selected_table={failed_sel!r}"
                                )
                        except Exception as _samp_exc:  # noqa: BLE001
                            trace_stdout(
                                f"Empty-result: Samples fetch error "
                                f"({type(_samp_exc).__name__})"
                            )
                    else:
                        trace_stdout(
                            "Empty-result: no selected_table — cannot fetch Samples"
                        )
                    corr = list(ctx.extra.get("entity_corrections") or [])
                    if not corr:
                        corr = corrections_from_samples(entities, samples)
                    src_sql = str(_to_run or _q or "")
                    # Cycle 77/78: yes→1 and product TM/punct fold via Samples.
                    lit_corr = corrections_from_sql_literals(src_sql, samples)
                    for a, b in lit_corr:
                        if not any(str(x[0]).lower() == str(a).lower() for x in corr):
                            corr.append((a, b))
                    if samples and entities:
                        extra = corrections_from_samples(entities, samples)
                        for a, b in extra:
                            if not any(str(x[0]).lower() == str(a).lower() for x in corr):
                                corr.append((a, b))
                    # Cycle 83: soft plural ONLY when Samples contain the singular.
                    if not corr:
                        for a, b in soft_plural_literal_corrections(
                            src_sql, samples_map=samples
                        ):
                            corr.append((a, b))
                    new_sql = rewrite_sql_literals_with_corrections(src_sql, corr)
                    if corr and new_sql.strip() and new_sql.strip() != src_sql.strip():
                        ctx.extra["empty_literal_repair_used"] = True
                        ctx.extra["entity_corrections"] = corr
                        clar = rewrite_question_with_corrections(
                            ctx.question, corr
                        )
                        if clar:
                            ctx.extra["clarified_question"] = clar
                        trace_stdout(
                            "Empty-result literal repair → "
                            + ", ".join(f"{a}→{b}" for a, b in corr)
                        )
                        trace_stdout(f"Repaired SQL (literal):\n{new_sql}")
                        _q = new_sql
                        sql_ctx.generated_sql = new_sql
                        continue
                    trace_stdout(
                        "Empty-result: no fuzzy/literal hit on selected-table Samples"
                    )
                    # Cycle 85: prefetch sibling candidates' Samples; deterministic
                    # rebind to a sample-hit table+literal before LLM alt-table thrash.
                    if not ctx.extra.get("empty_sample_rebind_used") and entities:
                        try:
                            from schema_linker import (
                                expand_shape_candidates_from_catalog,
                                prefetch_candidate_samples,
                                try_rebind_sql_to_sample_hit,
                            )

                            _rem = [
                                c
                                for c in (
                                    getattr(sql_ctx, "entity_table_candidates", None)
                                    or ctx.extra.get("entity_table_candidates")
                                    or []
                                )
                                if c
                                and c.lower().replace(" ", "")
                                != failed_sel.lower().replace(" ", "")
                            ]
                            _rem = expand_shape_candidates_from_catalog(
                                ctx.question, cat, existing=_rem, k=10
                            )
                            samples = prefetch_candidate_samples(
                                _rem,
                                cat,
                                samples_map=samples,
                                max_tables=4,
                            )
                            sql_ctx.categorical_samples = samples
                            ctx.extra["categorical_samples"] = samples
                            rebound = try_rebind_sql_to_sample_hit(
                                src_sql,
                                entities=entities,
                                samples_map=samples,
                                candidates=_rem,
                                catalog=cat,
                                failed_table=failed_sel,
                            )
                            if rebound:
                                import re as _re_rb

                                new_sql, corr = rebound
                                ctx.extra["empty_sample_rebind_used"] = True
                                ctx.extra["empty_literal_repair_used"] = True
                                ctx.extra["entity_corrections"] = corr
                                # Keep selected_table in sync with rebound FROM
                                # (avoids Auditor/intent using the failed table).
                                _m_from = _re_rb.search(
                                    r"(?is)\bFROM\s+(\[[^\]]+\]\s*\.\s*\[[^\]]+\])",
                                    new_sql,
                                )
                                if _m_from:
                                    _new_sel = _re_rb.sub(r"\s+", "", _m_from.group(1))
                                    sql_ctx.selected_table = _new_sel
                                    ctx.extra["selected_table"] = _new_sel
                                trace_stdout(
                                    "Empty-result sample-hit rebind → "
                                    + ", ".join(f"{a}→{b}" for a, b in corr)
                                )
                                trace_stdout(f"Repaired SQL (sample rebind):\n{new_sql}")
                                _q = new_sql
                                sql_ctx.generated_sql = new_sql
                                continue
                            trace_stdout(
                                "Empty-result: no sample-hit rebind among candidates"
                            )
                        except Exception as _reb_exc:  # noqa: BLE001
                            trace_stdout(
                                f"Empty-result sample rebind error "
                                f"({type(_reb_exc).__name__})"
                            )
                except Exception as _lit_exc:  # noqa: BLE001
                    try:
                        trace_stdout(
                            f"Empty-result literal path error ({type(_lit_exc).__name__})"
                        )
                    except Exception:  # noqa: BLE001
                        pass
            # Cycle 74: alt-table repair; 0-char → try next candidate (no instant no_rows).
            failed = str(getattr(sql_ctx, "selected_table", "") or "").strip()
            searched = list(ctx.extra.get("searched_tables") or [])
            if failed and failed not in searched:
                searched.append(failed)
            ctx.extra["searched_tables"] = searched
            remaining = [
                c
                for c in (
                    getattr(sql_ctx, "entity_table_candidates", None)
                    or ctx.extra.get("entity_table_candidates")
                    or []
                )
                if c
                and all(
                    c.lower().replace(" ", "") != s.lower().replace(" ", "")
                    for s in searched
                    if s
                )
            ]
            empty_tries = int(ctx.extra.get("empty_table_repair_tries") or 0)
            if entities and remaining and empty_tries < 2:
                from schema_linker import (
                    expand_shape_candidates_from_catalog,
                    prefer_sample_hit_candidate,
                    prefetch_candidate_samples,
                    question_has_strong_shape,
                    sql_binds_multiword_entity_to_id_column,
                )

                # Cycle 84: expand beyond probe shortlist with catalog shape tables.
                remaining = expand_shape_candidates_from_catalog(
                    ctx.question, cat, existing=remaining, k=10
                )
                ctx.extra["empty_table_repair_tries"] = empty_tries + 1
                sql_ctx.entity_table_candidates = remaining
                ctx.extra["entity_table_candidates"] = remaining
                samples_map = getattr(sql_ctx, "categorical_samples", None) or ctx.extra.get(
                    "categorical_samples"
                )
                if not isinstance(samples_map, dict):
                    samples_map = {}
                samples_map = prefetch_candidate_samples(
                    remaining, cat, samples_map=samples_map, max_tables=4
                )
                sql_ctx.categorical_samples = samples_map
                ctx.extra["categorical_samples"] = samples_map
                prefer, shape_cols = prefer_sample_hit_candidate(
                    ctx.question,
                    remaining,
                    entities=entities,
                    samples_map=samples_map,
                    catalog=cat,
                )
                # Cycle 84: NEVER force remaining[0] when shape gate rejects all.
                if not prefer:
                    trace_stdout(
                        "Empty-result table repair skipped — no shape-fit "
                        "candidate (will not thrash to shortlist[0])"
                        + (
                            " [strong_shape]"
                            if question_has_strong_shape(ctx.question)
                            else ""
                        )
                    )
                    ctx.extra["empty_table_repair_used"] = True
                    prefer = ""
                if prefer:
                    repair = (
                        f"Previous table {failed or '(unknown)'} returned 0 rows. "
                        f"Pick another from CANDIDATE TABLES "
                        f"({', '.join(remaining[:8])}); use exactly {prefer}. "
                        "Keep the same entity filters (N'...' / IN (...)). "
                        "Filter multi-word product/entity names only on name/title/"
                        "product_name columns — NEVER on *_id / sku / code columns. "
                        "Output valid JSON with selected_table and sql."
                    )
                    trace_stdout(
                        f"Empty-result table repair → {prefer}"
                        + (
                            f" (shape_cols={','.join(shape_cols[:4])})"
                            if shape_cols
                            else ""
                        )
                    )
                    arch = run_data_architect(sql_ctx, repair_instruction=repair)
                    sg_out = str(arch.get("raw") or "")
                    if sg_out:
                        ctx.append("Sql_Generator", sg_out)
                    new_q = parse_sql_generator_query(sg_out) or ""
                    if not new_q and str(sg_out or "").strip().upper().startswith(
                        ("SELECT", "WITH")
                    ):
                        new_q = str(sg_out).strip()
                    # Cycle 85: reject Product_ID = N'multi word product' repairs.
                    if new_q and any(
                        sql_binds_multiword_entity_to_id_column(new_q, e)
                        for e in entities
                    ):
                        trace_stdout(
                            "Empty-result repair rejected — entity bound to ID/SKU column"
                        )
                        new_q = ""
                    if new_q:
                        _q = new_q
                        sql_ctx.generated_sql = _q
                        if prefer and prefer not in searched:
                            searched.append(prefer)
                            ctx.extra["searched_tables"] = searched
                        trace_stdout(f"Repaired SQL (alt table):\n{_q}")
                        continue
                    # 0-char / unparseable: consume this candidate, try once more if left.
                    if prefer and prefer not in searched:
                        searched.append(prefer)
                        ctx.extra["searched_tables"] = searched
                    still = [
                        c
                        for c in remaining
                        if c.lower().replace(" ", "")
                        != (prefer or "").lower().replace(" ", "")
                    ]
                    if still and empty_tries + 1 < 2:
                        prefer2, _sc2 = prefer_sample_hit_candidate(
                            ctx.question,
                            still,
                            entities=entities,
                            samples_map=samples_map
                            if isinstance(samples_map, dict)
                            else None,
                            catalog=cat,
                        )
                        if not prefer2:
                            trace_stdout(
                                "Empty-result repair 0-char — no shape-fit next "
                                "candidate; skipping thrash"
                            )
                        else:
                            trace_stdout(
                                "Empty-result repair 0-char — trying next candidate"
                            )
                            ctx.extra["entity_table_candidates"] = still
                            sql_ctx.entity_table_candidates = still
                            arch = run_data_architect(
                                sql_ctx,
                                repair_instruction=(
                                    f"Use exactly {prefer2} as selected_table with valid sql JSON. "
                                    f"Prior repair returned empty. Candidates: {', '.join(still[:6])}."
                                ),
                            )
                            sg_out = str(arch.get("raw") or "")
                            if sg_out:
                                ctx.append("Sql_Generator", sg_out)
                            new_q = parse_sql_generator_query(sg_out) or ""
                            if new_q:
                                _q = new_q
                                sql_ctx.generated_sql = _q
                                ctx.extra["empty_table_repair_tries"] = empty_tries + 2
                                trace_stdout(f"Repaired SQL (alt table 2):\n{_q}")
                                continue
                    ctx.extra["empty_table_repair_used"] = True
                else:
                    ctx.extra["empty_table_repair_used"] = True
            else:
                ctx.extra["empty_table_repair_used"] = True
            try:
                from jev_trace import record_match_row_count

                record_match_row_count(0)
            except Exception:  # noqa: BLE001
                pass
            if core._emit_template_insight(gc, "[]"):
                from pipeline_exits import apply_exit_fields, trace_exit

                _searched = list(ctx.extra.get("searched_tables") or [])
                _exit_ctx = {"searched_tables": _searched} if _searched else {}
                trace_exit(
                    "pipeline_sql_no_rows",
                    question=ctx.question,
                    context=_exit_ctx,
                )
                base = build_response(
                    apply_exit_fields(
                        "pipeline_sql_no_rows",
                        question=ctx.question,
                        context=_exit_ctx,
                    ),
                    ctx.transcript,
                    analysis_type="SQL-based",
                )
                if _searched:
                    base["searched_tables"] = _searched
                return finish(
                    _attach_transcript(base, ctx),
                    termination_reason="pipeline_sql_no_rows",
                )
            break
        if _valid:
            from answer_template import insight_missing_row_text
            from insight_prompt import should_use_insight_llm

            from intent_judge import audit_answer_covers_db_rows

            def _insight_qa_from_transcript() -> str:
                for m in reversed(ctx.transcript or []):
                    if m.get("name") != "Insight_Generator":
                        continue
                    raw = str(m.get("content") or "")
                    try:
                        data = json.loads(raw.strip().strip("`").replace("```json", ""))
                        return str(data.get("query_answer") or "")
                    except json.JSONDecodeError:
                        return raw
                return ""

            def _retemplate_if_rows_missed(answer: str, *, why: str) -> bool:
                verdict = audit_answer_covers_db_rows(
                    question=ctx.question,
                    answer=answer,
                    result_payload=_sql_out or "",
                )
                if verdict.get("is_valid"):
                    return False
                extras = verdict.get("extra_columns") or []
                missing = verdict.get("missing_columns") or []
                requested = list(verdict.get("requested_columns") or [])
                trace_stdout(
                    "Format Auditor: reject — "
                    f"missing={missing or '—'} extra={extras or '—'} ({why})"
                )
                ctx.transcript = [
                    m for m in ctx.transcript if m.get("name") != "Insight_Generator"
                ]
                gc.messages[:] = ctx.transcript
                # Cycle 76: pass question + requested columns; re-audit after emit.
                if not core._emit_template_insight(
                    gc,
                    _sql_out or "",
                    require_schema=False,
                    question=ctx.question,
                    columns=requested or None,
                ):
                    return False
                trace_stdout(
                    "Format Auditor: re-ran template with asked fields only"
                )
                ans2 = _insight_qa_from_transcript()
                verdict2 = audit_answer_covers_db_rows(
                    question=ctx.question,
                    answer=ans2,
                    result_payload=_sql_out or "",
                )
                if verdict2.get("is_valid"):
                    trace_stdout("Format Auditor: second pass OK")
                    return True
                # Still invalid — strip again with requested only; if still bad, keep
                # stripped answer (better than Order_ID leak) and log.
                req2 = list(
                    verdict2.get("requested_columns") or requested or []
                )
                extras2 = verdict2.get("extra_columns") or []
                trace_stdout(
                    "Format Auditor: second pass still invalid — "
                    f"extra={extras2 or '—'}; forcing asked columns"
                )
                ctx.transcript = [
                    m for m in ctx.transcript if m.get("name") != "Insight_Generator"
                ]
                gc.messages[:] = ctx.transcript
                core._emit_template_insight(
                    gc,
                    _sql_out or "",
                    require_schema=False,
                    question=ctx.question,
                    columns=req2 or None,
                )
                return True

            # Cycle 70 WS1: template-first for simple SQL; Insight LLM only if needed.
            from insight_prompt import prefer_template_insight_first
            from question_shape import (
                answer_looks_like_scalar_prose,
                detect_question_shape,
                shape_wants_multi_row,
            )

            _wants_llm = should_use_insight_llm(ctx.question)
            _q_shape = detect_question_shape(ctx.question)
            if prefer_template_insight_first(ctx.question):
                _used_template = core._emit_template_insight(
                    gc, _sql_out or "", question=ctx.question
                )
                if not _used_template:
                    _used_template = core._emit_template_insight(
                        gc,
                        _sql_out or "",
                        require_schema=False,
                        question=ctx.question,
                    )
                # Cycle 72: list/top-N got scalar SQL → one shape repair.
                if (
                    not _used_template
                    and shape_wants_multi_row(_q_shape)
                    and not ctx.extra.get("shape_sql_repair_used")
                ):
                    ctx.extra["shape_sql_repair_used"] = True
                    repair = (
                        "Question wants a multi-row ranked/list answer. "
                        "Rewrite SQL to return multiple rows with a text dimension "
                        "column plus the metric (use TOP (N) when asked). "
                        "Do not return a single scalar aggregate."
                    )
                    trace_stdout(f"Shape SQL repair → {repair[:160]}")
                    arch = run_data_architect(sql_ctx, repair_instruction=repair)
                    sg_out = str(arch.get("raw") or "")
                    if sg_out:
                        ctx.append("Sql_Generator", sg_out)
                    _q = (
                        str(sql_ctx.generated_sql or "").strip()
                        or parse_sql_generator_query(sg_out)
                        or ""
                    )
                    if _q:
                        continue
                if _used_template:
                    _ans = _insight_qa_from_transcript()
                    if shape_wants_multi_row(_q_shape) and answer_looks_like_scalar_prose(
                        _ans
                    ):
                        ctx.transcript = [
                            m
                            for m in ctx.transcript
                            if m.get("name") != "Insight_Generator"
                        ]
                        gc.messages[:] = ctx.transcript
                        if core._emit_template_insight(
                            gc,
                            _sql_out or "",
                            require_schema=False,
                            question=ctx.question,
                        ):
                            _ans2 = _insight_qa_from_transcript()
                            if not answer_looks_like_scalar_prose(_ans2):
                                _ans = _ans2
                            else:
                                # Still scalar prose with multi-row ask — try SQL repair once.
                                if not ctx.extra.get("shape_sql_repair_used"):
                                    ctx.extra["shape_sql_repair_used"] = True
                                    repair = (
                                        "Answer collapsed to one number but the question "
                                        "asks for a list/top-N. Return multiple rows with "
                                        "name + metric."
                                    )
                                    trace_stdout(f"Shape SQL repair → {repair[:160]}")
                                    arch = run_data_architect(
                                        sql_ctx, repair_instruction=repair
                                    )
                                    sg_out = str(arch.get("raw") or "")
                                    if sg_out:
                                        ctx.append("Sql_Generator", sg_out)
                                    _q = (
                                        str(sql_ctx.generated_sql or "").strip()
                                        or parse_sql_generator_query(sg_out)
                                        or ""
                                    )
                                    if _q:
                                        continue
                    _retemplate_if_rows_missed(
                        _insight_qa_from_transcript(),
                        why="template missed rows",
                    )
                    from jev_trace import emit_user_progress
                    from progress_ui import STAGE_SYNTHESIS

                    emit_user_progress(STAGE_SYNTHESIS)
                    trace_stdout("SQL path: template Insight (skipped Insight LLM)")
                    base = build_response({}, ctx.transcript, analysis_type="SQL-based")
                    return finish(
                        _attach_transcript(base, ctx),
                        termination_reason="pipeline_sql_template",
                    )
                if not _wants_llm:
                    trace_stdout(
                        "SQL path: data-only question — skipping Insight LLM (no grounded template)"
                    )
                    return _finish_sql_honest_template(
                        ctx, finish=finish, question=ctx.question
                    )
            elif not _wants_llm:
                return _finish_sql_honest_template(
                    ctx, finish=finish, question=ctx.question
                )
            core._bind_insight_for_sql(gc)
            from insight_prompt import build_insight_system_message
            from jev_trace import get_executed_sqls

            _ex_sql = (get_executed_sqls() or [""])[-1]
            from API_unified import INSIGHT_PREVIEW_MAX_ROWS
            from sql_list_guard import truncate_sql_result_for_insight

            _preview, _shown, _total = truncate_sql_result_for_insight(
                str(_sql_out or ""),
                max_rows=int(INSIGHT_PREVIEW_MAX_ROWS),
            )
            _truncated = int(_total) > int(_shown)
            if _truncated:
                trace_stdout(
                    f"Insight: truncated result preview {_shown}/{_total} rows"
                )
            ins_prompt = build_insight_system_message(
                question=ctx.question,
                executed_sql=_ex_sql,
                result_preview=_preview,
                clarified_question=str(ctx.extra.get("clarified_question") or ""),
                entity_corrections=list(ctx.extra.get("entity_corrections") or []),
                preview_truncated=_truncated,
                preview_shown=int(_shown),
                preview_total=int(_total),
            )
            ins_out = agent_llm_turn(core.Insight_Generator, ins_prompt, sender=core.user_proxy)
            _parsed_ins = {}
            try:
                _parsed_ins = json.loads(str(ins_out or "").strip().strip("`").replace("```json", ""))
            except json.JSONDecodeError:
                _parsed_ins = {}
            _llm_qa = str(_parsed_ins.get("query_answer") or "")
            # Cycle 89: strip SQL-like AVG/SUM/COUNT formula lines from hero answer.
            if _llm_qa.strip():
                try:
                    from sql_how_calculated import ensure_formula_line

                    _qa2 = ensure_formula_line(_llm_qa, _ex_sql or "")
                    if _qa2 != _llm_qa:
                        _parsed_ins["query_answer"] = _qa2
                        _llm_qa = _qa2
                        try:
                            ins_out = json.dumps(_parsed_ins, ensure_ascii=False)
                        except Exception:  # noqa: BLE001
                            pass
                except Exception:  # noqa: BLE001
                    pass
            # Cycle 81: when Insight only saw a truncated preview, ground against
            # the preview payload — do NOT kill GPT voice for rows never shown.
            _ground_payload = _preview if _truncated else (_sql_out or "")
            _qa_ok = bool(_llm_qa.strip())
            _s13_fail = (not _qa_ok) or insight_missing_row_text(
                _llm_qa, _ground_payload
            ) or (
                not audit_answer_covers_db_rows(
                    question=ctx.question,
                    answer=_llm_qa,
                    result_payload=_ground_payload,
                ).get("is_valid")
            )
            if _s13_fail:
                ctx.transcript = [
                    m for m in ctx.transcript if m.get("name") != "Insight_Generator"
                ]
                gc.messages[:] = ctx.transcript
                if core._emit_template_insight(
                    gc,
                    _sql_out or "",
                    require_schema=False,
                    question=ctx.question,
                ):
                    trace_stdout(
                        "S13 grounding: You missed the rows — using template formatter"
                        + (" (truncated preview)" if _truncated else "")
                    )
                else:
                    ctx.append("Insight_Generator", ins_out)
            else:
                ctx.append("Insight_Generator", ins_out)
            if JEV_S9_EVAL_ENABLED and not JEV_SHADOW_MODE:
                from postchecks_async import PostcheckContext, dispatch_postchecks

                dispatch_postchecks(
                    PostcheckContext(
                        question=ctx.question,
                        route="sql",
                        trace_id=ctx.request_id,
                        insight_text=ins_out,
                    )
                )
            base = build_response({}, ctx.transcript, analysis_type="SQL-based")
            return finish(_attach_transcript(base, ctx), termination_reason="pipeline_sql_completed")
        _fail_reason = (
            f"SQL result check failed (error_type={_rcheck.get('error_type')!s}, "
            f"check={_rcheck!r})."
        )
        _early = _apply_validation_repair(_fail_reason)
        if isinstance(_early, dict) and _early:
            return _early
        if _early is None:
            continue
        break

    from pipeline_exits import apply_exit_fields, trace_exit

    trace_exit("pipeline_sql_honest_template", question=ctx.question)
    base = build_response(
        apply_exit_fields("pipeline_sql_honest_template", question=ctx.question),
        ctx.transcript,
        analysis_type="SQL-based",
    )
    return finish(_attach_transcript(base, ctx), termination_reason="pipeline_sql_honest_template")


def run_semantic_path(ctx: RequestContext, *, finish: Callable[..., dict]) -> dict:
    import asyncio

    import aurix_core as core
    from jev_trace import mark_agent_transition, record_termination
    from routing_s4 import append_synthetic_routing, S4Preflight

    gc = _proxy(ctx)
    pre = S4Preflight(handled=False, route="Semantic-based", next_agent="retriever", jev={})
    append_synthetic_routing(gc, ctx.question, pre)

    from jev_trace import emit_user_progress
    from progress_ui import STAGE_DOCUMENTS

    emit_user_progress(STAGE_DOCUMENTS)
    chunks = asyncio.run(core.extract_context(question=ctx.question))
    ctx.append("retriever", json.dumps(chunks, default=str))
    mark_agent_transition(core.retriever)

    if chunks.get("not_found"):
        from pipeline_exits import apply_exit_fields

        fields = apply_exit_fields("pipeline_semantic_not_found", question=ctx.question)
        msg = fields.get("llm_answer") or ""
        ctx.append("llm_answer_maker", msg)
        base = build_response(fields, ctx.transcript, analysis_type="Semantic-based")
        return finish(_attach_transcript(base, ctx), termination_reason="pipeline_semantic_not_found")

    from llm_answer_maker import build_docs_synthesizer_prompt

    prompt = build_docs_synthesizer_prompt(
        user_question=ctx.question,
        passages=chunks,
        chat_history=list(ctx.extra.get("chat_history") or []),
    )
    ans = agent_llm_turn(core.llm_answer_maker, prompt, sender=core.user_proxy)
    ctx.append("llm_answer_maker", ans)
    if not str(ans or "").strip():
        from pipeline_exits import apply_exit_fields

        fields = apply_exit_fields("pipeline_semantic_not_found", question=ctx.question)
        base = build_response(fields, ctx.transcript, analysis_type="Semantic-based")
        return finish(_attach_transcript(base, ctx), termination_reason="pipeline_semantic_not_found")

    from API_unified import JEV_S13_CRITIC_ENABLED

    if JEV_S13_CRITIC_ENABLED:
        from gate_inputs import parse_vector_context
        from postchecks_async import PostcheckContext, dispatch_postchecks

        _chunks = parse_vector_context(json.dumps(chunks))
        dispatch_postchecks(
            PostcheckContext(
                question=ctx.question,
                route="semantic",
                trace_id=ctx.request_id,
                answer_text=ans,
                chunks=_chunks,
            )
        )

    base = build_response({"llm_answer": ans}, ctx.transcript, analysis_type="Semantic-based")
    return finish(_attach_transcript(base, ctx), termination_reason="pipeline_semantic_completed")


def run_pipeline(
    question: str,
    *,
    request_id: str,
    route: str | None,
    next_agent: str | None,
    finish: Callable[..., dict],
    base_response: dict | None = None,
    trace_t0: float | None = None,
    chat_history: list | None = None,
) -> dict:
    """Dispatch SQL / semantic pipeline after pre-chat S1+S4."""
    from jev_trace import begin_chat_phase, use_request_trace

    use_request_trace(request_id, t0=trace_t0)
    from request_state import sync_safety_for_request

    sync_safety_for_request(request_id)
    begin_chat_phase()
    ctx = RequestContext(request_id=request_id, question=question)
    if chat_history:
        ctx.extra["chat_history"] = list(chat_history)
    ctx.analysis_type = _s4_label(route)

    import aurix_core as core
    from request_state import jev_route_next_agent

    dest = next_agent or jev_route_next_agent()
    if dest == "Eryl_agent" or ctx.analysis_type == "Semantic-based":
        return run_semantic_path(ctx, finish=finish)
    return run_sql_path(ctx, finish=finish)
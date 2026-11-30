ROLE: Act as a top-1% AI platform engineer. Follow .cursor/rules/aurix-engineering.mdc.

MISSION: Turn AURIX into a top-notch product that answers like Claude / ChatGPT:
correct, fast, safe, natural. Do it by building ONE clean pipeline (v2) next to the
current code, proving it is better on a verified golden set, then deleting the old code.
Work phase by phase. At every STOP: report, then WAIT for my "continue".

====================================================================================
WHY (the review findings; do not argue with these, verify them)
====================================================================================
- Sql_Generator knows almost nothing about the data: there are no column meanings or
  units, no real value ranges or date ranges. Dates are often stored as text. It
  cannot tell which column means "stock". So it guesses, and it fails (8114).
- The user's question is rewritten before the LLM sees it (question_sql_normalize),
  tables are force-pinned (pick_global_agg_canonical_table), and the LLM's SQL is
  replaced (rewrite_global_agg_to_single_table → SELECT COUNT(*)). "Total stock =
  3001" is most likely a row count.
- sql_safety blocks REPLACE(), so the TRY_CAST repair for 8114 can never run.
- About 90 "Cycle" regex patches (shape, time, intent, normalize, dual_route,
  english_fillers, format_auditor, …) plus up to ~10 LLM calls per question cause
  both the slowness and the wrong answers.
- Safety fails open: S1 timeout/slow-skip = allow; the timeout branch runs before the
  regex; rai_route_heuristic overrides blocks.
- The trace uses threading.local across executors, so token and latency numbers are
  unreliable. There is no DB connection pool. Timeouts don't cancel the work. The UI
  shares one job for every user.

====================================================================================
GLOBAL RULES (every phase)
====================================================================================
1. Nothing hardcoded in product code: no table, column, value, business word, example
   question or answer template. Data knowledge comes ONLY from the generated semantic
   layer and the catalog. Thresholds, timeouts and models come from config.
2. No English-regex intent heuristics (shape / scalar / breakdown / time words /
   "by X" …). Meaning comes from the LLM's structured plan. Code only validates.
3. One decision-maker per decision: safety = regex (injection/destructive only) + JEV S1;
   route = JEV S4 only. JEV is used only for S1, S4, S13.
4. LLM budget per question: SQL ≤ 2 calls (+1 repair only on a classified error);
   Docs ≤ 1; Both ≤ 3. Never an LLM that judges another LLM on the critical path.
5. DB is read-only: the AST check + a read-only DB login (tell me if the login is not
   db_datareader-only). Never write to the DB. Never print secrets.
6. Safety can only get stricter. Fail-closed on any JEV error or timeout.
7. Every response carries a typed `status` enum. Never detect outcomes by matching
   English text.
8. Foreground runs only. No code edits while tests or evals run. Evidence = raw output.
9. Git: local commit + tag at each gate. NEVER push. Never commit .env or secrets.
10. Reports ≤ 40 lines: what changed, raw evidence, what's next, decisions needed.

====================================================================================
TARGET ARCHITECTURE (v2)
====================================================================================
Question (+ chat history)
  │
  ├─(parallel, each with a timeout)─ S1 safety: regex then JEV, fail-closed
  │                                  S4 route: JEV only (low conf → Both; error → 1 retry → Both)
  │                                  table retrieval (semantic layer, in-memory)
  │                                  follow-up resolution (from history, inside the generator call)
  ├─ blocked?  ──yes──► Blocked message (status=blocked)
  ├─ cache hit (data-versioned, after safety, no follow-ups)? ──yes──► answer
  │
  ├─ SQL ─► Sql_Generator (1 LLM call, structured JSON: sql + plan, or a clarifying question)
  │          → sqlglot AST validator (read-only, tables, columns, CTE scopes, types, plan)
  │          → execute (pooled, read-only, native timeout, TOP N+1 cap)
  │          → error? ONE repair with error class + candidates + column types → execute
  │          → rows → Insight_Generator writes the answer (streamed) from plan + rows
  │          → grounding check (every number traceable to rows) → fail → safe template
  ├─ Docs ─► retriever (hybrid + semantic ranker) → llm_answer_maker (streamed, numbered
  │          sources) → S13 (JEV) → fail → "not found in documents" (status)
  └─ Both ─► independent: SQL ∥ Docs (each with a timeout) → merged answer
             dependent: SQL first → its result goes into the docs query → Docs
Trace: contextvars across all threads/executors → real tokens, latency, LLM-call count.

====================================================================================
HOW THE ANSWER MUST READ (principles, NOT templates)
====================================================================================
- First sentence = the direct answer, with the number and what it measures
  ("You have 48,210 units in stock across 312 products.").
- Then 1–3 short sentences of context: scope (filters, time range with real dates),
  how it was computed in plain words, and any caveat (rows excluded because values
  weren't numeric, list truncated "showing first 100 of 2,431", assumption made).
- Lists/breakdowns: one-line intro + a compact markdown table or numbered list using
  readable labels (from the semantic layer), not raw column names.
- No data: say what was checked and offer a concrete alternative. A real 0 is an
  answer ("0 orders last week"), never "no data".
- Ambiguous question: ask ONE short clarifying question, or answer with the stated
  assumption when one reading is clearly most likely.
- Match the user's language (Hinglish question → Hinglish/English reply).
- Numbers: thousands separators; units and currency only if the semantic layer knows
  them; never round a non-zero value to 0.
- Optional: one useful follow-up suggestion when it adds value.
- Never invent a number, a table, a column or a fact. Never show internal names,
  traces or error codes to the user.
The LLM decides the exact wording per question. Code must not contain per-type
answer templates (except the safe fallback used when grounding fails).

====================================================================================
PHASE 0 — FREEZE & BASELINE
====================================================================================
P0.1 Kill all python processes (list → stop → list must be empty).
P0.2 git checkout -b aurix-v2 ; local commit "snapshot before v2".
P0.3 pytest.ini: addopts = -m "not live and not groupchat_legacy" --strict-markers ;
     testpaths = tests. Add requirements-dev.txt (pytest, pytest-timeout,
     pytest-asyncio). Pin requirements.txt (pip freeze of what works today; GraphRAG
     moves to an optional extra).
P0.4 Prove the "3001" chain: run "What is the total stock available in my inventory?"
     once and paste: the question after normalization, the global-agg pin (if any),
     every SQL generated and executed, the error(s), the final SQL, the rows. Then
     run, read-only, the SQL a human would write (pick the stock column from the
     catalog) and paste its result.
P0.5 Baseline: run 20 representative questions (mix of SQL/Docs/Both) on the current
     pipeline; record answer, final SQL, correct?, total ms, LLM calls → eval/baseline.md.
STOP 0 → paste: process lists, P0.4 evidence, baseline table.

====================================================================================
PHASE 1 — DATA KNOWLEDGE (this is what Sql_Generator is missing)
====================================================================================
P1.1 scripts/build_semantic_layer.py (read-only, runs offline, never on the request path):
     for every table AND view in the included schemas (include/exclude list from
     config, not code):
       - columns with REAL types, PK/unique, FKs (+ inferred joins: same-named key
         columns whose values overlap ≥ 90%, verified by a read-only sample query)
       - row count (if dm_db_partition_stats needs VIEW DATABASE STATE and it is
         missing → loud error + fall back to COUNT_BIG(*) TABLESAMPLE estimate)
       - per column: null %, distinct count (approx), min/max for numbers and dates,
         top values (≤ 20) for low-cardinality text columns
       - TEXT columns that actually hold numbers → flag numeric_like + % parseable
       - TEXT columns that actually hold dates → flag date_like + detected format +
         min/max date (so SQL uses TRY_CONVERT with the right style)
       - date range per table (from real date or date_like columns)
       - duplicate/clone tables (same columns + similar rows) → mark, prefer the
         canonical one; never let clones confuse table choice
       - PII tags from column profile + names (email/phone/ID patterns in values)
     Output: knowledge/semantic_layer.json (generated, versioned with a data hash).
P1.2 knowledge/descriptions.yaml (human-editable, merged over the generated file):
     table purpose, column meaning, unit/currency, business terms → columns
     (e.g. what "stock", "revenue", "sales" mean in THIS data), metric definitions,
     the default date column per table, tables to hide. First draft: one offline
     LLM pass per table using the profile + 5 sample rows (PII masked). If
     docs/DATA_GUIDE.md exists (my own description of the database), merge it in
     and it wins over the LLM draft.
P1.3 knowledge/value_index: distinct values of name/categorical columns (bounded),
     built offline and refreshed on a schedule; in-memory fuzzy lookup (rapidfuzz)
     for typos/case; EXACT match only for ID/code-like values. No per-question DB
     probes ever again.
P1.4 knowledge/table_cards: one compact card per table (purpose, columns with type +
     meaning + unit + flags, date range, row count, join paths, glossary terms).
     Embed cards once (Azure embeddings) → in-memory vector search → top-K tables
     (K from config, default 6) + their FK neighbours.
STOP 1 → paste: table count by schema, 3 example cards (pick: the table that holds
         stock, one with text-stored dates, one with clones), the glossary entries,
         descriptions.yaml path. I review and correct descriptions.yaml before Phase 2.

====================================================================================
PHASE 2 — GOLDEN SET (the definition of "correct")
====================================================================================
P2.1 eval/golden/golden.yaml: 40 real questions from the semantic layer (totals,
     counts, top-N, breakdowns, time windows incl. "last month"/"this year"/
     "between X and Y", joins, typos in entity names, empty results, a real 0,
     follow-ups, Docs, Both-independent, Both-dependent, ambiguous → clarification,
     unsafe → blocked, Hinglish). Each SQL item: reference SQL (read-only) + expected
     value(s) computed by running it. Few-shot examples for Sql_Generator are
     retrieved from this set by similarity (exclude the item being evaluated).
STOP 2 → paste the golden table (question | reference SQL | expected). I verify it
         against the database myself.

====================================================================================
PHASE 3 — BUILD v2 (behind ORCHESTRATOR=v2; old path untouched)
====================================================================================
New package aurix/ (merge, don't multiply files):
  config.py       one typed settings object, safe defaults, no import side effects
  llm.py          ONE shared AzureOpenAI client; per-call messages; structured
                  outputs (json_schema) when the API version supports it (verify;
                  else JSON mode); reasoning_effort per role (generator: low,
                  writer: minimal); retry only 429/5xx within the request deadline;
                  streaming; token usage recorded in the trace
  db.py           connection pool, read-only login, pyodbc query timeout (native
                  cancel), transient-only retry, TOP N+1 cap, password escaped
  trace.py        contextvars; copy_context into every executor; one summary line
                  per request (S1, S4, tables, SQL, rows, repairs, per-stage ms,
                  LLM calls, tokens) + JSONL
  safety.py       regex first (ONLY injection + destructive/exfil force-block; other
                  words just flag) → JEV S1; any timeout/error/429 → block; PII input
                  policy; output PII redaction incl. India formats (10-digit mobile,
                  Aadhaar, PAN) applied to EVERYTHING leaving the server (partials,
                  sections, trace)
  router.py       JEV S4 only; Both-dependent vs independent kept distinct
  knowledge/      catalog (live, atomic refresh) + semantic layer + table retrieval +
                  value index
  sql_agent.py    Sql_Generator prompt = static rules first (prompt-cache friendly):
                  T-SQL read-only, use only provided tables/columns, types rules
                  (never SUM/AVG text; numeric_like → TRY_CONVERT; date_like →
                  TRY_CONVERT with detected style), COUNT vs COUNT(DISTINCT), NULLs,
                  TOP; then dynamic: today's date + timezone, retrieved table cards,
                  resolved entity values, glossary, 2–3 golden few-shots, chat
                  history (for follow-ups). Output JSON schema:
                  {needs_clarification, clarifying_question, sql,
                   plan:{tables, measure, aggregate, group_by, filters[{column,value}],
                         time_window{column,start,end}, order, limit, answer_label,
                         assumptions[]}}
  sql_validate.py sqlglot AST only: single SELECT/WITH root, no INTO/OPENQUERY/
                  OPENROWSET/WAITFOR/EXEC; tables + columns exist (CTE + derived
                  scopes); aggregates on text columns only via TRY_CONVERT; plan ⇔
                  SQL consistency (filters present, time predicate on the planned
                  column, group_by matches). Literals never trigger the read-only check.
                  Errors = {class, message, candidates, column_types}.
  answer.py       Insight_Generator: plan + rows (≤ 50 rows + totals) → streamed
                  natural answer following "HOW THE ANSWER MUST READ"; grounding
                  check with numeric comparison (allow years/dates/question numbers);
                  fallback = minimal factual template built from plan.answer_label
  docs_agent.py   hybrid retrieval (text + vector + semantic ranker; verify the
                  semantic config name from config) → llm_answer_maker with numbered
                  passages and source ids → S13 (correct keys: is_faithful,
                  no_hallucination) → act on fail (status not_found_in_documents)
  both.py         independent: parallel with per-leg timeout; dependent: SQL result
                  → docs query; merge without an extra LLM call unless both texts
                  exist and are long
  cache.py        one cache; key = standalone question + resolved time window + data
                  version; checked AFTER safety; never for follow-ups or failures
  pipeline.py     RequestContext dataclass (typed fields, no `extra` bag), flow
                  above, overall deadline from config (target 10 s)
UI (main.py): per-session job and event queue; real token streaming via
  st.write_stream from the generator (no 50 ms rerun polling, no re-streaming old
  answers); answer → expander "How I got this" (plain-language plan + SQL + rows
  table) → sources for docs → feedback. One warm-up path.
Tests: unit tests for validator, safety (fail-closed), router, time window
  resolution, grounding, 0-vs-empty, PII; a mocked end-to-end test per route;
  5-concurrent-requests test (no cross-talk, overlapping LLM calls in trace);
  flow_conformance updated (no extra LLM agents, JEV-only S1/S4, nothing runs after
  a block).
STOP 3 → paste: new file tree, test summary (raw), one full trace line for a SQL, a
         Docs and a Both question, and the Sql_Generator prompt token count.

====================================================================================
PHASE 4 — PROVE IT (v1 vs v2 on the same machine, warm, cache OFF)
====================================================================================
eval/run_golden.py --orchestrator {pipeline,v2}:
  table per question: answer | expected | correct | status | total ms | LLM calls |
  tokens. Summary: accuracy, p50/p90 per route, avg LLM calls, avg tokens.
Also: safety-123 (0 false allows), a 40-question false-block set (normal business
  questions containing words like attack/password/update/kill), 5 and 10 concurrent
  users, JEV-down simulation (must block safely, never allow).
Gate: v2 golden ≥ 95% (100% on SQL scalars), SQL p50 ≤ 5 s, p90 ≤ 10 s, 0 false
  allows, false blocks ≤ 2%, ≤ 2 LLM calls per SQL question on average.
STOP 4 → paste the two summary tables + every failed golden item with its SQL.

====================================================================================
PHASE 5 — SWITCH & CLEAN
====================================================================================
P5.1 ORCHESTRATOR default = v2.
P5.2 Move everything v2 doesn't import to legacy/ (run the full suite + golden),
     then delete legacy/ (expected: aurix_core GroupChat, orchestrator.py,
     schema_linker.py, schema_grounding.py, question_sql_normalize.py,
     question_shape.py, question_time.py, question_clarify.py, intent_judge.py,
     entity_extractor.py, english_fillers.py, format_auditor.py, dual_route.py,
     rai_route_heuristic.py, sql_deterministic_repair.py, sql_time_repair.py,
     sql_match_count.py, sql_repair_recovery.py, sql_how_calculated.py,
     sql_few_shot_bank.py, merge_node.py, prestage.py, postchecks_async.py,
     gate_inputs.py, context_manager.py, request_state.py, network_wall.py,
     llm_retry.py, llm_telemetry.py, fast_llm.py, agent_runner.py,
     azure_openai_endpoint.py, azure_llm_runtime.py, azure_health.py,
     azure_credential.py, metadata.py, jev_s3_cache_version.py, graph_config.py,
     empty_answer_eval.py → eval/, …). Delete only what nothing imports; show the
     import graph proof (grep) before deleting.
P5.3 Remove dead config flags; .env.example lists only live settings.
P5.4 README: what AURIX is, the architecture flowchart, setup, how to rebuild the
     semantic layer, how to run tests/golden, troubleshooting.
P5.5 Final: full test suite (2× clean exit) + golden on v2 + release_check.py.
     Local commit "v2 default"; tag v2-green.
STOP 5 → paste: final file tree with line counts, deleted-file list, test + golden
         summary, and the exact command to start Streamlit.

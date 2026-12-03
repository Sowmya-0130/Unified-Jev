# AURIX v3: safe, grounded Q&A over Azure SQL and documents

AURIX answers business questions from your Azure SQL databases and your documents. It streams the answer while it works. JEV (OpenJev) makes every safety, routing and grounding decision, and nothing is shown unless it is supported by data or a source passage.

```
python serve.py          # warms the backend first, then starts the UI (recommended)
```

## Architecture (matches the target diagram)

```
User question
  │
  ├─ in parallel, about 1 s; nothing executes before S1 says ALLOWED
  │    Safety (JEV S1 + rules) · Route (JEV S4) · Schema linking (code, live catalog)
  │    Cache lookup (JEV S3) · question embedding · document retrieval (read-only)
  │
  ├─ Gatekeeper (code): Blocked → stop · Cached → answer now · Unclear → clarification buttons
  │
  ├─ database ──► Sql_Generator (1 LLM call + verified examples) ─► SQL valid? (code) ─no─► repair once
  │                └► Sql_tool (pooled, read-only) ─► rows? ─no─► template (filters + time window)
  │                   └► table (deterministic) ─► Insight_Generator (streamed) ─► grounded? ─no─► regenerate once, then template
  │
  ├─ documents ─► retriever (JEV S10 mode) ─► llm_answer_maker (streamed)
  │                └► grounded? (code + JEV S13) ─no─► regenerate once ─► still no ─► verbatim passages
  │
  ├─ both ──────► database and documents in parallel, merged into one answer
  │
  └─ answer shown ─► background, logs only: evaluation_agent + critic_agent (JEV S9)
```

| Diagram box | File |
|---|---|
| Safety (JEV S1 + rules) | `agents/safety.py` |
| Route (JEV S4) | `agents/router.py` |
| Schema linking | `agents/schema_linker.py` (`link_schema`) |
| Cache lookup (JEV S3) | `agents/cache.py` |
| Go ahead? (gatekeeper) | `core/gatekeeper.py` |
| Sql_Generator + few-shot examples | `agents/sql_generator.py`, `agents/sql_examples.py` |
| SQL valid? (code check) | `agents/sql_validator.py` |
| Sql_tool (async pool, read-only) | `integrations/sql_pool.py`, `integrations/readonly_sql.py` |
| Rows found? / template / Insight_Generator | `agents/insight_generator.py`, `agents/answer_format.py` |
| retriever (JEV S10 mode, optional GraphRAG) | `agents/retriever.py` |
| llm_answer_maker (streamed) | `agents/answer_maker.py` |
| Grounded? (JEV S13 + code) / passages | `agents/grounding.py` |
| Clarification options | `agents/schema_linker.py` (`decide_dataset` options) |
| evaluation_agent, critic_agent | `agents/telemetry.py` |
| Wiring of the whole diagram | `core/orchestrator.py`, `core/flows.py` |
| JEV client (breaker, retries, deadlines) | `integrations/jev.py` |
| Azure OpenAI (JSON + token streaming) | `integrations/llm.py` |
| UI | `app/streamlit_app.py`, `app/components.py`, `app/styles.py` |

### Safety rules that never change

- **S1 is fail-closed.** If JEV can't answer, the question is refused. A cached answer is served only after S1 allows the question.
- **S13 is fail-closed.** An unavailable critic means the document answer is withdrawn.
- **Numbers are checked in code.** Every number in a written answer must appear in the result rows or in the source passages, otherwise the answer is regenerated or dropped.
- **The database is read-only.** Every query is checked as SELECT-only, and connections always roll back.
- **No hardcoding.** The Python contains no question ids, table names or business words; all of that comes from `knowledge/`.
- **Every request has a 14 s deadline** (`AURIX_REQUEST_DEADLINE_S`), and every JEV, LLM and DB call is bounded by it.

## Set up (Windows / PowerShell)

```powershell
cd D:\Unified-Jev-v3
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\Unified-SingleDB\.env .env                      # your existing settings; never commit it
Copy-Item ..\Unified-SingleDB\knowledge\cache -Recurse knowledge\cache   # embedding cache (avoids re-embedding)
python -m scripts.check_env                                  # names only, never values
python -m scripts.prewarm --ask "Employees per department?"
python serve.py
```

`serve.py` warms everything (DB pool, LLM, embeddings, document index, JEV) in the same process before
the UI starts, and a keep-warm thread re-checks JEV every 4 minutes (`AURIX_KEEPWARM_S`).
Set `JEV_MAX_CONCURRENCY=4` (S1, S4 and S10 run in parallel). New settings are listed in `.env.example`.

## Tests and evaluation

```powershell
python -m pytest -q -m "not live"                    # offline: routing, SQL repair, grounding gates, cache, UI, end-to-end
$env:AURIX_GOLDEN_FILE="eval/golden/golden.yaml";     python eval/run_golden.py | Out-File -Encoding utf8 eval_golden.txt
$env:AURIX_GOLDEN_FILE="eval/golden/holdout2.yaml";   python eval/run_golden.py | Out-File -Encoding utf8 eval_holdout2.txt
$env:AURIX_GOLDEN_FILE="eval/golden/regression.yaml"; python eval/run_golden.py | Out-File -Encoding utf8 eval_regression.txt
```

Evaluation runs are blind:
- the answer cache and telemetry are off;
- the graded answer is the deterministic one;
- the streamed insight is off unless `AURIX_INSIGHT_ENABLED=1` is set.

The UI reports two times: **first answer** (when the table or first token appears) and **total**.

## Few-shot examples

`knowledge/sql_examples.yaml` holds human-verified `(dataset, question, sql)` examples. A 👍 in the UI adds one. Don't put golden, holdout or regression questions there, because then the evaluation is no longer blind.

## Logs

- Terminal: an `[AURIX xxxxxx]` timeline for every request, showing who decided what and how long each step took.
- `logs/telemetry.jsonl`: one line per request (status, route, latencies, gate verdicts, JEV S9 scores).
- `logs/feedback.jsonl`: 👍/👎 from the UI.

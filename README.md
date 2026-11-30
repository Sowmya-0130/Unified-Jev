# AURIX — Unified Retrieval & Intelligence

Natural-language questions over Azure SQL + Azure AI Search, with a code orchestrator, schema linking, and Streamlit chat UI.

## Prerequisites

- Python 3.11+ (3.12 recommended)
- ODBC Driver 18 for SQL Server
- Azure OpenAI, Azure SQL, and (optional) Azure AI Search credentials

## Setup

```powershell
cd D:\Unified-SingleDB
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Edit .env: AZURE_OPENAI_*, AZURE_SQL_*, AZURE_SEARCH_*, JEV_* as needed
```

Key `.env` knobs (see `.env.example` for the full list):

| Variable | Purpose |
|----------|---------|
| `ORCHESTRATOR=pipeline` | Code pipeline (default); `groupchat` is legacy |
| `AZURE_LLM_PRICE_PER_1K=in,out` | USD per 1K prompt/completion tokens (cost telemetry) |
| `SCHEMA_LINK_TOP_K=2` | Max tables linked into Sql_Generator |
| `SQL_GROUNDING_LIVE_ENABLED=true` | Verify entities / sample rows from live SQL |
| `SEMANTIC_CACHE_ENABLED=true` | Disk semantic answer cache |
| `TRACE_PRINT_SUMMARY=true` | Live `[AURIX]` lines in the Streamlit terminal |

## Run UI

```powershell
streamlit run main.py
```

The v2 pipeline is enabled by default (`AURIX_V2=1`). To add a dataset:

1. Declare its tables and metadata in `knowledge/datasets.yaml`.
2. Run `python scripts/enrich_from_datasets.py` to refresh profiles and generated glossary data.
3. Run `python scripts/rebuild_glossary_measures.py` to review the glossary rebuild preview. Review generated changes before promoting them to `knowledge/glossary.yaml`.

Run the Golden and Holdout suites with:

```powershell
$env:AURIX_GOLDEN_PIPELINE = "v2"
$env:AURIX_GOLDEN_FILE = "golden.yaml"
python eval/run_golden.py
$env:AURIX_GOLDEN_FILE = "holdout.yaml"
python eval/run_golden.py
```

Feedback (👍/👎) under each assistant answer appends to `.cache/feedback.jsonl` without re-running the pipeline (Streamlit fragment).

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
# Live DB/Search (optional):
.\.venv\Scripts\python.exe -m pytest tests/ -m live -q
```

## Branch / git

Working branch: `aurix/pipeline-a2`. Do not commit secrets (`.env`). Manual commit/push only when requested.

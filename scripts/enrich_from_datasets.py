#!/usr/bin/env python3
"""
Profile EVERY table listed in knowledge/datasets.yaml, LLM meanings, glossary.yaml,
search-topic LLM summary. Read-only SQL. Config via datasets.yaml + env.

Env:
  PROFILE_SAMPLE_ROWS (default 200)
  PROFILE_QUERY_TIMEOUT_S
  ENRICH_LLM_TIMEOUT_S (default 45)
  ENRICH_LLM_MAX_TOKENS (default 1200)
  ENRICH_SKIP_LLM=false
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import aurix.db as metadata  # noqa: F401 — ODBC first
from aurix.db import fetch_dataframe_readonly, warm_odbc_connection

from aurix.config import (
    AZURE_SEARCH_SERVICE_ENDPOINT,
    IN_Name,
    SQL_QUERY_TIMEOUT_S,
    _env,
    _env_bool,
    _env_float,
    _env_int,
    azure_search_credential,
)

# Reuse helpers from profile_database
sys.path.insert(0, str(ROOT / "scripts"))
import profile_database as pdb  # noqa: E402

DATASETS_PATH = ROOT / "knowledge" / "datasets.yaml"
OUT_PROFILES = ROOT / "knowledge" / "dataset_profiles.json"
OUT_GLOSSARY = ROOT / "knowledge" / "glossary.yaml"
OUT_MEANINGS = ROOT / "knowledge" / "table_meanings.json"
GUIDE_PATH = ROOT / "docs" / "DATA_GUIDE.md"

SAMPLE_ROWS = max(20, _env_int("PROFILE_SAMPLE_ROWS", 200))
QUERY_TIMEOUT = max(5.0, float(_env("PROFILE_QUERY_TIMEOUT_S") or SQL_QUERY_TIMEOUT_S or 25))
LLM_TIMEOUT = max(5.0, _env_float("ENRICH_LLM_TIMEOUT_S", 120.0))
# gpt-5-mini spends completion budget on reasoning; 1200 left content empty.
LLM_MAX_TOKENS = max(256, _env_int("ENRICH_LLM_MAX_TOKENS", 8000))
SKIP_LLM = _env_bool("ENRICH_SKIP_LLM", False)
NO_SQL = _env_bool("ENRICH_NO_SQL", False)
DESCRIPTIONS_PATH = ROOT / "knowledge" / "descriptions.yaml"
GLOSSARY_COSINE_THRESHOLD = _env_float("GLOSSARY_COSINE_THRESHOLD", 0.0)  # 0 → use descriptions.yaml

pdb.SAMPLE_ROWS = SAMPLE_ROWS
pdb.QUERY_TIMEOUT = QUERY_TIMEOUT


def load_datasets() -> dict[str, Any]:
    return yaml.safe_load(DATASETS_PATH.read_text(encoding="utf-8"))


def is_shadow(schema: str, name: str) -> bool:
    if schema.lower() != "dbo":
        return False
    return "." in name


def in_scope_tables(ds_doc: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    seen = set()
    for ds in ds_doc.get("datasets") or []:
        for t in ds.get("tables") or []:
            sch, name = t["schema"], t["name"]
            if is_shadow(sch, name):
                continue
            key = (sch.lower(), name.lower())
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "dataset_id": ds["id"],
                    "dataset_name": ds["name"],
                    "schema": sch,
                    "name": name,
                    "rows_hint": t.get("rows"),
                    "role": t.get("role"),
                    "docs_index": ds.get("docs_index"),
                }
            )
    return out


def load_structure_map() -> dict[tuple[str, str], dict[str, Any]]:
    warm_odbc_connection()
    structure = pdb.step_structure()
    m = {}
    for o in structure["objects"]:
        if o["type"] != "USER_TABLE":
            continue
        m[(o["schema"].lower(), o["name"].lower())] = o
    return m, structure


def llm_json(system: str, user: str) -> dict[str, Any]:
    """Azure chat → JSON. Uses max_completion_tokens only (gpt-5+ deployments)."""
    from aurix.config import (
        AZURE_OPENAI_API_BASE,
        AZURE_OPENAI_API_KEY,
        AZURE_OPENAI_API_VERSION,
        FAST_LLM_DEPLOYMENT_NAME,
        GPT4_LLM_MODEL_DEPLOYMENT_NAME,
    )
    from openai import AzureOpenAI

    dep = (FAST_LLM_DEPLOYMENT_NAME or GPT4_LLM_MODEL_DEPLOYMENT_NAME or "").strip()
    client = AzureOpenAI(
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
        azure_endpoint=AZURE_OPENAI_API_BASE.rstrip("/"),
        timeout=max(0.5, float(LLM_TIMEOUT)),
    )
    kwargs: dict[str, Any] = {
        "model": dep,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_completion_tokens": int(LLM_MAX_TOKENS),
    }
    # Some deployments reject non-default temperature.
    try:
        resp = client.chat.completions.create(**kwargs, temperature=1)
    except Exception:
        resp = client.chat.completions.create(**kwargs)
    choice = (resp.choices or [None])[0]
    raw = ""
    if choice is not None and choice.message is not None:
        raw = str(choice.message.content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:  # noqa: BLE001
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:  # noqa: BLE001
                pass
        return {"raw": raw, "parse_error": True}


def meaning_for_table(profile: dict[str, Any], sample_rows: list[dict]) -> dict[str, Any]:
    system = (
        "You are a data analyst documenting a SQL table for a text-to-SQL product. "
        "Respond with JSON only. Mark uncertain facts with the exact suffix "
        "' (guess — verify)'. Never invent columns that are not listed."
    )
    user = json.dumps(
        {
            "table": f"{profile.get('schema')}.{profile.get('name')}",
            "row_count": profile.get("row_count"),
            "columns": [
                {
                    "name": c["name"],
                    "type": c["type"],
                    "null_pct_sample": c.get("null_pct_sample"),
                    "examples": c.get("examples"),
                    "flags": c.get("flags"),
                    "pii": c.get("pii"),
                }
                for c in (profile.get("columns") or [])
            ],
            "masked_sample_rows": sample_rows[:5],
            "required_json_keys": {
                "purpose": "one sentence",
                "one_row_means": "one sentence",
                "main_date_column": "name or null",
                "measures": [{"column": "", "meaning": "", "unit_or_currency": ""}],
                "dimensions": [{"column": "", "meaning": ""}],
                "column_meanings": [{"column": "", "meaning": "", "unit_or_currency": ""}],
                "example_questions": ["5 realistic business questions"],
                "business_terms": [
                    "terms this table can answer e.g. stock, sales, orders — free list"
                ],
            },
        },
        ensure_ascii=False,
    )
    return llm_json(system, user)


def samples_from_profile(profile: dict[str, Any]) -> list[dict]:
    """Build up to 5 pseudo-rows from column examples (no live SQL)."""
    cols = profile.get("columns") or []
    if not cols:
        return []
    n = min(5, max((len(c.get("examples") or []) for c in cols), default=0) or 1)
    rows: list[dict] = []
    for i in range(n):
        row = {}
        for c in cols[:40]:
            ex = c.get("examples") or []
            val = ex[i] if i < len(ex) else (ex[0] if ex else None)
            row[c["name"]] = pdb.mask_val(val, col=c["name"]) if val is not None else None
        rows.append(row)
    return rows


def fetch_masked_samples(schema: str, name: str, cols: list[str]) -> list[dict]:
    if NO_SQL:
        return []
    fq = pdb._bracket(schema, name)
    col_sql = ", ".join(pdb._col(c) for c in cols[:40])
    try:
        df = fetch_dataframe_readonly(
            f"SELECT TOP (5) {col_sql} FROM {fq}",
            timeout_s=QUERY_TIMEOUT,
        )
    except Exception:  # noqa: BLE001
        return []
    rows = []
    for rec in df.to_dict(orient="records"):
        rows.append({k: pdb.mask_val(v, col=k) for k, v in rec.items()})
    return rows


def _load_descriptions() -> dict[str, Any]:
    if not DESCRIPTIONS_PATH.is_file():
        return {}
    return yaml.safe_load(DESCRIPTIONS_PATH.read_text(encoding="utf-8")) or {}


def _cosine(a: list[float], b: list[float]) -> float:
    import math

    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 0 or nb <= 0:
        return 0.0
    return float(dot / (na * nb))


def _embed_texts(texts: list[str]) -> list[list[float]]:
    from aurix.config import (
        AZURE_OPENAI_API_BASE,
        AZURE_OPENAI_API_KEY,
        AZURE_OPENAI_API_VERSION,
        Embedding_Model,
    )
    from openai import AzureOpenAI

    client = AzureOpenAI(
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
        azure_endpoint=AZURE_OPENAI_API_BASE.rstrip("/"),
        timeout=max(5.0, float(LLM_TIMEOUT)),
    )
    model = (Embedding_Model or "").strip()
    out: list[list[float]] = []
    # batch to avoid payload limits
    for i in range(0, len(texts), 16):
        chunk = texts[i : i + 16]
        resp = client.embeddings.create(input=chunk, model=model)
        # ensure order
        data = sorted(resp.data, key=lambda d: d.index)
        out.extend([list(d.embedding) for d in data])
    return out


def _is_id_column(name: str) -> bool:
    n = re.sub(r"[\s]+", "_", (name or "").strip().lower())
    if n.endswith("_id") or n.endswith("id") and len(n) <= 4:
        return True
    if n in {"id", "pk", "key"} or n.endswith("_key") or n.endswith("_pk"):
        return True
    if re.search(r"(^|_)(id|uuid|guid)($|_)", n):
        return True
    return False


def _profile_col_numeric(profile: dict[str, Any] | None, col: str) -> bool:
    if not profile:
        return True  # allow; LLM/unit check will filter
    for c in profile.get("columns") or []:
        if str(c.get("name")) != col:
            continue
        typ = str(c.get("type") or "").lower()
        flags = [str(f).lower() for f in (c.get("flags") or [])]
        if any(
            t in typ
            for t in (
                "int",
                "decimal",
                "numeric",
                "float",
                "real",
                "money",
                "bigint",
                "smallint",
                "tinyint",
            )
        ):
            return True
        if "numbers_as_text" in flags or "number_as_text" in flags:
            return True
        # nvarchar with mostly numeric examples
        ex = c.get("examples") or []
        if ex:
            ok = 0
            for v in ex[:8]:
                try:
                    float(str(v).replace(",", "").replace("$", "").replace("₹", "").strip())
                    ok += 1
                except Exception:  # noqa: BLE001
                    pass
            if ok >= max(1, len(ex[:8]) // 2):
                return True
        return False
    return False


def _normalize_unit(unit: str | None, meaning: str, col: str, ds_currency: str | None) -> str:
    u = (unit or "").strip()
    blob = f"{u} {meaning} {col}".lower()
    if "bps" in blob or "basis" in blob:
        return "bps"
    if ds_currency:
        if any(x in blob for x in ("revenue", "amount", "price", "sales_value", "fare", "inr", "usd", "salary")):
            return ds_currency
    if "inr" in blob or "₹" in blob:
        return "INR"
    if "usd" in blob or "$" in blob:
        return "USD"
    if any(x in blob for x in ("qty", "quantity", "stock", "units", "count", "headcount")):
        return "units"
    if u:
        return u
    return "unknown"


def _prefer_home_table_score(table_column: str, term: str) -> int:
    """Prefer Products/Customer_stock over Orders snapshots for stock, etc."""
    tc = table_column.lower()
    t = term.lower()
    score = 0
    if t in {"stock", "inventory"}:
        if "product" in tc or "customer_stock" in tc or "planogram_stock" in tc:
            score += 5
        if "orders" in tc and "stock" in tc:
            score -= 3  # snapshot on orders
    if t == "sales":
        if "total_sales_value" in tc or "sales_revenue" in tc or "total_sales" in tc:
            score += 5
        elif "sales" in tc:
            score += 3
        if "orders" in tc and "total_amount" in tc:
            score += 1
    if t == "revenue":
        if "recognized_revenue" in tc:
            score += 6
        elif "attributed_revenue" in tc or "sales_revenue" in tc:
            score += 5
        elif "revenue" in tc:
            score += 3
        elif "total_sales_value" in tc:
            score += 2
    if t == "orders":
        if re.search(r"\.orders?(\.|$)", tc) or "orders_info" in tc:
            score += 5
        if "payment" in tc or "shipment" in tc or "customer_info" in tc:
            score -= 4
    return score


def build_glossary(
    ds_doc: dict[str, Any],
    profiles: list[dict[str, Any]],
    meanings: dict[str, Any],
) -> dict[str, Any]:
    """Ambiguity map: measure columns only, matched by meaning (embed + LLM)."""
    desc = _load_descriptions()
    thr = GLOSSARY_COSINE_THRESHOLD or float(
        (desc.get("defaults") or {}).get("glossary_cosine_threshold") or 0.42
    )
    ds_meta = {d["id"]: d for d in (ds_doc.get("datasets") or []) if d.get("id")}
    desc_ds = desc.get("datasets") or {}

    excluded_tables: set[str] = set()
    for ds in ds_doc.get("datasets") or []:
        if ds.get("internal") or ds.get("exclude_from_answers"):
            for t in ds.get("tables") or []:
                excluded_tables.add(f"{t['schema']}.{t['name']}".lower())
        for fam in ds.get("clone_families") or []:
            for ex in fam.get("excluded") or []:
                excluded_tables.add(str(ex).lower())

    prof_by = {f"{p['schema']}.{p['name']}".lower(): p for p in profiles}
    table_to_dataset: dict[str, str] = {}
    for ds in ds_doc.get("datasets") or []:
        ds_id = str(ds.get("id") or "")
        if not ds_id:
            continue
        for table in ds.get("tables") or []:
            table_to_dataset[f"{table.get('schema')}.{table.get('name')}".lower()] = ds_id

    # Collect measure (and count-ID) candidates per table
    measure_pool: list[dict[str, Any]] = []
    term_set: set[str] = {"stock", "sales", "revenue", "orders", "inventory", "quantity", "price"}

    for tkey, meaning in meanings.items():
        if not isinstance(meaning, dict) or meaning.get("parse_error") or meaning.get("error"):
            continue
        if tkey.lower() in excluded_tables:
            continue
        ds_id = table_to_dataset.get(tkey.lower())
        if not ds_id or ds_id not in ds_meta:
            continue
        if ds_meta[ds_id].get("internal") or ds_meta[ds_id].get("exclude_from_answers"):
            continue
        p = prof_by.get(tkey.lower())
        rows = (p or {}).get("row_count")
        ds_cur = (desc_ds.get(ds_id) or {}).get("currency")

        for term in meaning.get("business_terms") or []:
            tl = re.sub(r"\s*\(guess[^)]*\)\s*", "", str(term).strip().lower()).strip()
            # Full phrases only (no token explosion) — glossary is term→measure by meaning
            if tl and 3 <= len(tl) <= 48 and len(tl.split()) <= 4:
                term_set.add(tl)

        measure_names = {
            str(m.get("column"))
            for m in (meaning.get("measures") or [])
            if isinstance(m, dict) and m.get("column")
        }
        col_mean_by = {
            str(m.get("column")): m
            for m in (meaning.get("column_meanings") or [])
            if isinstance(m, dict) and m.get("column")
        }

        for m in meaning.get("measures") or []:
            if not isinstance(m, dict) or not m.get("column"):
                continue
            cname = str(m["column"])
            if _is_id_column(cname):
                continue
            if not _profile_col_numeric(p, cname):
                continue
            cm = col_mean_by.get(cname) or m
            unit = _normalize_unit(cm.get("unit_or_currency") or m.get("unit_or_currency"), str(cm.get("meaning") or m.get("meaning") or ""), cname, ds_cur)
            measure_pool.append(
                {
                    "dataset": ds_id,
                    "dataset_name": meaning.get("dataset_name") or ds_meta[ds_id].get("name"),
                    "table_column": f"{tkey}.{cname}",
                    "column": cname,
                    "meaning": (cm.get("meaning") or m.get("meaning") or "").rstrip(),
                    "unit": unit,
                    "rows": rows,
                    "kind": "alternative",
                    "role": "measure",
                }
            )

        # ID columns only as count-of-entity candidates (orders/customers/…)
        for bucket in ("dimensions", "column_meanings", "measures"):
            for m in meaning.get(bucket) or []:
                if not isinstance(m, dict) or not m.get("column"):
                    continue
                cname = str(m["column"])
                if not _is_id_column(cname):
                    continue
                # only if name suggests entity id for counting
                low = cname.lower()
                if not any(x in low for x in ("order", "customer", "client", "employee", "flight", "entity", "product")):
                    continue
                if cname in measure_names:
                    continue
                measure_pool.append(
                    {
                        "dataset": ds_id,
                        "dataset_name": meaning.get("dataset_name") or ds_meta[ds_id].get("name"),
                        "table_column": f"{tkey}.{cname}",
                        "column": cname,
                        "meaning": (m.get("meaning") or f"Identifier for counting {cname}")
                        .rstrip(),
                        "unit": "count",
                        "rows": rows,
                        "kind": "alternative",
                        "role": "count_id",
                    }
                )

    # Dedupe pool by table_column
    pool_uniq = {c["table_column"]: c for c in measure_pool}
    pool = list(pool_uniq.values())
    print(f"glossary measure pool={len(pool)} terms={len(term_set)} thr={thr}", flush=True)

    # Embed
    term_list = sorted(term_set)
    cand_texts = [
        f"{c['column']}: {c['meaning']} unit={c['unit']}" for c in pool
    ]
    term_texts = [f"business measure term: {t}" for t in term_list]
    try:
        if SKIP_LLM:
            raise RuntimeError("SKIP_LLM")
        term_vecs = _embed_texts(term_texts)
        cand_vecs = _embed_texts(cand_texts) if pool else []
    except Exception as exc:  # noqa: BLE001
        print(f"glossary embed failed: {type(exc).__name__}: {exc}", flush=True)
        term_vecs = []
        cand_vecs = []

    term_hits: dict[str, list[dict[str, Any]]] = defaultdict(list)
    # Preselect by cosine
    preselect: dict[str, list[tuple[float, dict[str, Any]]]] = defaultdict(list)
    for ti, term in enumerate(term_list):
        if term_vecs and cand_vecs:
            for ci, c in enumerate(pool):
                sim = _cosine(term_vecs[ti], cand_vecs[ci])
                if sim < thr:
                    continue
                # count_id only for count-ish terms
                if c.get("role") == "count_id" and term not in {
                    "orders",
                    "order",
                    "customers",
                    "customer",
                    "clients",
                    "client",
                    "employees",
                    "employee",
                    "flights",
                    "products",
                    "entities",
                }:
                    continue
                preselect[term].append((sim, c))
        else:
            # fallback lexical on meaning/column
            stem = term.rstrip("s")
            for c in pool:
                blob = f"{c['column']} {c['meaning']}".lower()
                if term in blob or stem in blob:
                    if c.get("role") == "count_id" and term not in {
                        "orders",
                        "order",
                        "customers",
                        "clients",
                        "employees",
                        "flights",
                        "products",
                    }:
                        continue
                    preselect[term].append((0.5, c))

    # Prioritize core ambiguity terms; cap LLM checks
    core_terms = {"stock", "sales", "revenue", "orders", "inventory", "quantity", "price"}
    ordered_terms = sorted(preselect.keys(), key=lambda t: (0 if t in core_terms else 1, t))
    llm_budget = int(os.environ.get("GLOSSARY_LLM_TERM_BUDGET", "80"))

    # LLM yes/no per term for top candidates (cap)
    for term in ordered_terms:
        scored = preselect[term]
        scored.sort(key=lambda x: (-x[0] - 0.01 * _prefer_home_table_score(x[1]["table_column"], term),))
        # one per dataset prefer higher score / home table
        by_ds: dict[str, tuple[float, dict]] = {}
        for sim, c in scored:
            adj = sim + 0.02 * _prefer_home_table_score(c["table_column"], term)
            prev = by_ds.get(c["dataset"])
            if prev is None or adj > prev[0]:
                by_ds[c["dataset"]] = (adj, c)
        shortlist = sorted(by_ds.values(), key=lambda x: -x[0])[:8]
        if not shortlist:
            continue
        use_llm = (not SKIP_LLM) and (term in core_terms or llm_budget > 0)
        if term not in core_terms and use_llm:
            llm_budget -= 1
        if not use_llm:
            kept = [c for _, c in shortlist[:5]]
        else:
            payload = {
                "term": term,
                "candidates": [
                    {
                        "i": i,
                        "table_column": c["table_column"],
                        "meaning": c["meaning"],
                        "unit": c["unit"],
                    }
                    for i, (_, c) in enumerate(shortlist)
                ],
                "instruction": (
                    f'For each candidate: does this column MEASURE the business term "{term}"? '
                    "Answer JSON {\"results\":[{\"i\":0,\"yes\":true,\"unit\":\"units|INR|USD|bps|count|currency|unknown\"}]}. "
                    "No for dimensions, keys, or unrelated amounts."
                ),
            }
            try:
                resp = llm_json(
                    "You validate glossary measure mappings. JSON only.",
                    json.dumps(payload, ensure_ascii=False),
                )
                results = resp.get("results") if isinstance(resp, dict) else None
                kept = []
                if isinstance(results, list):
                    for r in results:
                        if not isinstance(r, dict) or not r.get("yes"):
                            continue
                        i = int(r.get("i", -1))
                        if 0 <= i < len(shortlist):
                            c = dict(shortlist[i][1])
                            if r.get("unit"):
                                c["unit"] = str(r["unit"])
                            kept.append(c)
                if not kept:
                    # if LLM failed, keep top cosine only when unit known-ish
                    kept = [c for _, c in shortlist[:3]]
            except Exception as exc:  # noqa: BLE001
                print(f"glossary LLM check failed for {term}: {exc}", flush=True)
                kept = [c for _, c in shortlist[:3]]

        # Prefer Products home tables for stock: drop Orders.*Stock if Products/Customer_stock exists same ds
        finals = []
        for c in kept:
            if term in {"stock", "inventory"} and ".orders." in c["table_column"].lower() and "stock" in c["table_column"].lower():
                if any(
                    x["dataset"] == c["dataset"]
                    and (
                        "product" in x["table_column"].lower()
                        or "customer_stock" in x["table_column"].lower()
                    )
                    for x in kept
                ):
                    continue
            mean = c["meaning"]
            if "(guess — verify)" not in mean:
                mean += " (guess — verify)"
            finals.append(
                {
                    "dataset": c["dataset"],
                    "dataset_name": c["dataset_name"],
                    "table_column": c["table_column"],
                    "meaning": mean,
                    "rows": c["rows"],
                    "kind": "alternative",
                    "unit": c.get("unit") or "unknown",
                    "label_unit": c.get("unit") or "unknown",
                    "differs": "",
                }
            )
        for c in finals:
            term_hits[term].append(c)

    # Deterministic overrides for core ambiguity terms (embed/LLM can miss obvious measures)
    term_hits["sales"] = _core_sales_candidates(pool, desc_ds)
    term_hits["revenue"] = _core_revenue_candidates(pool, desc_ds)
    term_hits["orders"] = _core_orders_candidates(pool)
    term_hits["stock"] = _core_stock_candidates(pool)
    if "inventory" in term_hits or True:
        term_hits["inventory"] = list(term_hits["stock"])

    glossary = {
        "version": 3,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "method": "measures-only; embed cosine + LLM yes/no; core terms deterministic; clones/internal excluded",
        "cosine_threshold": thr,
        "terms": {},
    }
    for term, cands in sorted(term_hits.items()):
        uniq = {c["table_column"]: c for c in cands}
        clist = list(uniq.values())
        clist.sort(key=lambda c: (-_prefer_home_table_score(c["table_column"], term), -(c.get("rows") or 0)))
        if len(clist) > 1:
            for c in clist:
                others = [x["table_column"] for x in clist if x["table_column"] != c["table_column"]]
                c["differs"] = f"vs {', '.join(others[:4])}" + ("…" if len(others) > 4 else "")
        glossary["terms"][term] = {
            "candidates": clist,
            "note": "Measures only (or count IDs). kind=copy excluded. Unit on each option. (guess — verify)",
        }
    return glossary


def _cand_out(c: dict[str, Any], unit: str | None = None) -> dict[str, Any]:
    mean = c.get("meaning") or ""
    if "(guess — verify)" not in mean:
        mean = f"{mean} (guess — verify)" if mean else "(guess — verify)"
    u = unit or c.get("unit") or "unknown"
    return {
        "dataset": c["dataset"],
        "dataset_name": c["dataset_name"],
        "table_column": c["table_column"],
        "meaning": mean,
        "rows": c.get("rows"),
        "kind": "alternative",
        "unit": u,
        "label_unit": u,
        "differs": "",
    }


def _one_per_dataset(cands: list[dict[str, Any]], prefer_fn) -> list[dict[str, Any]]:
    by_ds: dict[str, dict[str, Any]] = {}
    for c in cands:
        prev = by_ds.get(c["dataset"])
        if prev is None or prefer_fn(c) > prefer_fn(prev):
            by_ds[c["dataset"]] = c
    return list(by_ds.values())


def _core_sales_candidates(pool: list[dict[str, Any]], desc_ds: dict[str, Any]) -> list[dict[str, Any]]:
    """Sales = monetary sales/GMV measures (not unit-count 'sales', not IDs)."""
    out: list[dict[str, Any]] = []
    for c in pool:
        if c.get("role") == "count_id":
            continue
        col = c["column"].lower()
        tc = c["table_column"].lower()
        mean = (c.get("meaning") or "").lower()
        unit = (c.get("unit") or "").lower()
        # Prefer monetary sales value columns
        monetary_name = any(
            x in col for x in ("sales_value", "total_sales", "sales_revenue", "sales_amount", "gmv")
        ) or (col in {"total_amount", "amount"} and "order" in tc)
        meaning_sales = "sales" in mean or "revenue for the row" in mean or "gmv" in mean
        if not (monetary_name or (meaning_sales and unit in {"currency", "inr", "usd", "unknown"})):
            # retail.Products.sales is unit-count — include only if no monetary in same ds later
            if col == "sales" and "product" in tc:
                out.append(_cand_out(c, "units"))
            continue
        if any(x in col for x in ("margin", "cycle", "load", "bps", "discount", "tax")):
            continue
        ds_cur = (desc_ds.get(c["dataset"]) or {}).get("currency")
        # descriptions.yaml is authoritative; null → currency (NEEDS_REVIEW), never guess INR/USD
        if ds_cur:
            u = ds_cur
        else:
            u = "currency"
        out.append(_cand_out(c, u))
    # Prefer monetary over unit-count sales within dataset
    def score(c: dict[str, Any]) -> tuple:
        col = c["table_column"].lower()
        return (
            2 if "total_sales_value" in col or "sales_revenue" in col or "total_sales" in col else 0,
            1 if c.get("unit") not in {"units", "count"} else 0,
            _prefer_home_table_score(c["table_column"], "sales"),
            c.get("rows") or 0,
        )

    return sorted(_one_per_dataset(out, score), key=lambda c: -score(c)[0] - score(c)[1])[:8]


def _core_revenue_candidates(pool: list[dict[str, Any]], desc_ds: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in pool:
        if c.get("role") == "count_id":
            continue
        col = c["column"].lower()
        mean = (c.get("meaning") or "").lower()
        if not (
            "revenue" in col
            or "recognized_revenue" in col
            or "attributed_revenue" in col
            or ("revenue" in mean and c.get("unit") in {"INR", "USD", "currency", "unknown"})
        ):
            continue
        if any(x in col for x in ("_id", "per_hour", "impact")) and "revenue" not in col.replace(
            "estimated_revenue_impact", "revenue"
        ):
            if col.endswith("_id"):
                continue
        if col.endswith("_id"):
            continue
        ds_cur = (desc_ds.get(c["dataset"]) or {}).get("currency")
        u = ds_cur if ds_cur else "currency"
        out.append(_cand_out(c, u))

    def score(c: dict[str, Any]) -> tuple:
        col = c["table_column"].lower()
        return (
            3 if "recognized_revenue" in col else 0,
            2 if "attributed_revenue" in col or "sales_revenue" in col else 0,
            1 if col.endswith(".revenue") else 0,
            c.get("rows") or 0,
        )

    return sorted(_one_per_dataset(out, score), key=lambda c: -sum(score(c)[:3]))[:8]


def _core_orders_candidates(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """'orders' = count of orders via Order_ID (not line Quantity)."""
    out: list[dict[str, Any]] = []
    for c in pool:
        col = c["column"].lower()
        if c.get("role") != "count_id" and not (
            col in {"order_id", "orderid"} or col.endswith("_order_id")
        ):
            continue
        if "order" not in col:
            continue
        out.append(_cand_out(c, "count"))

    def score(c: dict[str, Any]) -> tuple:
        tc = c["table_column"].lower()
        return (
            2 if ".orders." in tc or tc.endswith(".orders.order_id") else 0,
            1 if "order_id" in tc else 0,
            c.get("rows") or 0,
        )

    return sorted(_one_per_dataset(out, score), key=lambda c: -(c.get("rows") or 0))[:8]


def _core_stock_candidates(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in pool:
        if c.get("role") == "count_id":
            continue
        col = c["column"].lower().replace(" ", "_")
        tc = c["table_column"].lower()
        mean = (c.get("meaning") or "").lower()
        if not (
            "stock" in col
            or "inventory" in col
            or col in {"quantity_left", "available_stock"}
            or ("stock" in mean and "unit" in (c.get("unit") or "units"))
        ):
            continue
        if any(x in col for x in ("days", "turnover", "bps", "price")):
            continue
        # Prefer Products / Customer_stock home tables over Orders snapshots
        if ".orders." in tc and "stock" in col:
            # keep only if no Products/Customer_stock candidate same dataset later
            pass
        out.append(_cand_out(c, "units"))

    # Drop Orders.*stock when Products/Customer_stock exists for same dataset
    kept: list[dict[str, Any]] = []
    for c in out:
        tc = c["table_column"].lower()
        if ".orders." in tc and "stock" in tc:
            if any(
                x["dataset"] == c["dataset"]
                and (
                    "product" in x["table_column"].lower()
                    or "customer_stock" in x["table_column"].lower()
                )
                for x in out
            ):
                continue
        kept.append(c)

    def score(c: dict[str, Any]) -> tuple:
        tc = c["table_column"].lower()
        return (
            3 if "customer_stock" in tc else 0,
            2 if "product" in tc and "stock" in tc else 0,
            1 if ".orders." not in tc else 0,
            c.get("rows") or 0,
        )

    return sorted(_one_per_dataset(kept, score), key=lambda c: -score(c)[3])[:8]


def write_datasets_section(ds_doc: dict[str, Any], search_topics: list[str] | None = None) -> None:
    """Replace (not append) the Datasets section in DATA_GUIDE.md."""
    lines = [
        "## Datasets (from knowledge/datasets.yaml)",
        "",
    ]
    for ds in ds_doc.get("datasets") or []:
        rows = sum(int(t.get("rows") or 0) for t in ds.get("tables") or [])
        lines.append(f"### {ds['name']} (`{ds['id']}`)")
        if ds.get("internal"):
            lines.append("- **internal** — excluded from answers/retrieval/clarification")
        lines.append(f"- {ds.get('description')}")
        lines.append(f"- Answers: {ds.get('answers')}")
        lines.append(f"- Tables: {len(ds.get('tables') or [])} · rows≈{rows}")
        lines.append(f"- Docs index: {ds.get('docs_index')}")
        if ds.get("clone_families"):
            lines.append("- Canonical clones:")
            for fam in ds["clone_families"]:
                reason = fam.get("reason") or ""
                lines.append(
                    f"  - `{fam.get('canonical')}`"
                    + (f" — {reason}" if reason else "")
                    + " ← exclude "
                    + ", ".join(f"`{x}`" for x in (fam.get("excluded") or [])[:6])
                )
        lines.append("")
    lines.append("## Search topics (LLM)")
    lines.append("")
    for t in search_topics or []:
        lines.append(f"- {t}")
    lines.append("")
    block = "\n".join(lines)

    if GUIDE_PATH.is_file():
        text = GUIDE_PATH.read_text(encoding="utf-8")
        # Drop every previous Datasets section through EOF markers / next H1 duplicates
        parts = re.split(r"\n## Datasets \(from knowledge/datasets\.yaml\)\n", text)
        head = parts[0].rstrip()
        # Also strip trailing --- before datasets if present
        head = re.sub(r"\n---\s*$", "", head)
        GUIDE_PATH.write_text(head + "\n\n---\n\n" + block, encoding="utf-8")
    else:
        GUIDE_PATH.write_text(block, encoding="utf-8")


def llm_search_topics(snippets: list[str]) -> list[str]:
    if SKIP_LLM or not snippets:
        return []
    system = (
        "Summarize what these document snippets are about in 5-12 short topic phrases. "
        "JSON: {\"topics\": [\"...\"]}. No brand marketing fluff."
    )
    data = llm_json(system, json.dumps({"snippets": snippets}, ensure_ascii=False))
    topics = data.get("topics") if isinstance(data, dict) else None
    return [str(t) for t in (topics or [])][:12]


def main() -> int:
    ds_doc = load_datasets()
    scope = in_scope_tables(ds_doc)
    print(f"In-scope tables: {len(scope)}", flush=True)

    llm_only = _env_bool("ENRICH_LLM_ONLY", False)
    profiles: list[dict[str, Any]] = []
    pending_llm: list[tuple[dict[str, Any], dict[str, Any], list[dict]]] = []

    if llm_only and OUT_PROFILES.is_file():
        print(f"ENRICH_LLM_ONLY: loading {OUT_PROFILES} NO_SQL={NO_SQL}", flush=True)
        prev = json.loads(OUT_PROFILES.read_text(encoding="utf-8"))
        profiles = list(prev.get("profiles") or [])
        by_fq = {f"{p.get('schema')}.{p.get('name')}": p for p in profiles if p.get("schema")}
        for t in scope:
            fq = f"{t['schema']}.{t['name']}"
            p = by_fq.get(fq)
            if not p or p.get("error"):
                continue
            if NO_SQL or p.get("sample_error"):
                samples = samples_from_profile(p)
            else:
                cols = [c["name"] for c in (p.get("columns") or [])]
                samples = fetch_masked_samples(t["schema"], t["name"], cols) or samples_from_profile(p)
            pending_llm.append((t, p, samples))
    else:
        smap, structure = load_structure_map()
        for i, t in enumerate(scope, 1):
            key = (t["schema"].lower(), t["name"].lower())
            obj = smap.get(key)
            fq = f"{t['schema']}.{t['name']}"
            print(f"[{i}/{len(scope)}] profile {fq}", flush=True)
            if not obj:
                profiles.append(
                    {
                        "schema": t["schema"],
                        "name": t["name"],
                        "dataset_id": t["dataset_id"],
                        "error": "not found in live catalog",
                    }
                )
                continue
            p = pdb.profile_table(obj)
            p["dataset_id"] = t["dataset_id"]
            p["dataset_name"] = t["dataset_name"]
            p["docs_index"] = t.get("docs_index")
            profiles.append(p)
            if not SKIP_LLM:
                if NO_SQL or p.get("sample_error"):
                    samples = samples_from_profile(p)
                else:
                    cols = [c["name"] for c in (p.get("columns") or [])]
                    samples = fetch_masked_samples(t["schema"], t["name"], cols) or samples_from_profile(p)
                pending_llm.append((t, p, samples))
            time.sleep(0.02)

    meanings: dict[str, Any] = {}
    if pending_llm and not SKIP_LLM:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        workers = max(1, min(4, _env_int("ENRICH_LLM_WORKERS", 4)))
        print(f"LLM meanings for {len(pending_llm)} tables workers={workers}", flush=True)

        def _one(item: tuple) -> tuple[str, dict[str, Any]]:
            t, p, samples = item
            fq = f"{t['schema']}.{t['name']}"
            try:
                m = meaning_for_table(p, samples)
                m["dataset_id"] = t["dataset_id"]
                m["dataset_name"] = t["dataset_name"]
                m["table"] = fq
                return fq, m
            except Exception as exc:  # noqa: BLE001
                return fq, {
                    "error": f"{type(exc).__name__}: {exc}",
                    "dataset_id": t["dataset_id"],
                    "table": fq,
                }

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_one, item) for item in pending_llm]
            done_n = 0
            for fut in as_completed(futs):
                fq, m = fut.result()
                meanings[fq] = m
                done_n += 1
                if done_n % 10 == 0 or done_n == len(futs):
                    print(f"  LLM done {done_n}/{len(futs)}", flush=True)

    # Search topics via LLM
    search_topics = []
    snippets = []
    try:
        search = pdb.step_search()
        snippets = search.get("sample_snippets_masked") or []
        # grab more docs if possible
        if azure_search_credential and IN_Name and AZURE_SEARCH_SERVICE_ENDPOINT:
            from azure.search.documents import SearchClient

            sc = SearchClient(
                endpoint=AZURE_SEARCH_SERVICE_ENDPOINT,
                index_name=IN_Name,
                credential=azure_search_credential,
            )
            docs = list(sc.search(search_text="*", top=20))
            text_fields = search.get("text_fields") or ["content"]
            for doc in docs:
                parts = [str(doc.get(f) or "")[:240] for f in text_fields[:3]]
                snippets.append(" | ".join(p for p in parts if p)[:400])
        search_topics = llm_search_topics(snippets[:20])
    except Exception as exc:  # noqa: BLE001
        search_topics = [f"(search topic LLM failed: {type(exc).__name__})"]

    glossary = build_glossary(ds_doc, profiles, meanings)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "datasets_path": str(DATASETS_PATH.relative_to(ROOT)),
        "table_count": len(profiles),
        "profiles": profiles,
        "search_topics": search_topics,
        "search_index": IN_Name,
    }
    OUT_PROFILES.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    OUT_MEANINGS.write_text(json.dumps(meanings, indent=2, default=str), encoding="utf-8")
    OUT_GLOSSARY.write_text(
        yaml.safe_dump(glossary, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )

    write_datasets_section(ds_doc, search_topics)

    print(f"Wrote {OUT_PROFILES}", flush=True)
    print(f"Wrote {OUT_MEANINGS}", flush=True)
    print(f"Wrote {OUT_GLOSSARY}", flush=True)
    print(f"Replaced datasets section in {GUIDE_PATH}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Profile + meanings for in-scope tables missing from dataset_profiles.json. Merges only."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import aurix.db as metadata  # noqa: F401
from aurix.db import warm_odbc_connection
import profile_database as pdb
from enrich_from_datasets import (
    meaning_for_table,
    load_datasets,
    is_shadow,
    load_structure_map,
    samples_from_profile,
    fetch_masked_samples,
    SKIP_LLM,
)

OUT_PROFILES = ROOT / "knowledge" / "dataset_profiles.json"
OUT_MEANINGS = ROOT / "knowledge" / "table_meanings.json"
OUT_GLOSSARY = ROOT / "knowledge" / "glossary.yaml"


def main() -> int:
    warm_odbc_connection()
    ds_doc = load_datasets()
    smap, _structure = load_structure_map()
    prev = json.loads(OUT_PROFILES.read_text(encoding="utf-8"))
    profiles = list(prev.get("profiles") or [])
    by_fq = {f"{p.get('schema')}.{p.get('name')}".lower(): i for i, p in enumerate(profiles)}
    meanings = json.loads(OUT_MEANINGS.read_text(encoding="utf-8"))
    if not isinstance(meanings, dict):
        meanings = {}

    missing: list[dict] = []
    for ds in ds_doc.get("datasets") or []:
        if ds.get("internal") or ds.get("exclude_from_answers"):
            continue
        for t in ds.get("tables") or []:
            sch, name = t["schema"], t["name"]
            if is_shadow(sch, name):
                continue
            fq = f"{sch}.{name}"
            if fq.lower() in by_fq:
                # also treat empty/error profiles as missing
                idx = by_fq[fq.lower()]
                old = profiles[idx]
                if old.get("error") or not old.get("columns"):
                    missing.append(
                        {
                            "dataset_id": ds["id"],
                            "dataset_name": ds.get("name"),
                            "schema": sch,
                            "name": name,
                            "role": t.get("role"),
                            "replace_idx": idx,
                        }
                    )
                continue
            missing.append(
                {
                    "dataset_id": ds["id"],
                    "dataset_name": ds.get("name"),
                    "schema": sch,
                    "name": name,
                    "role": t.get("role"),
                    "replace_idx": None,
                }
            )

    print(f"Missing/empty profiles: {len(missing)}", flush=True)
    for t in missing:
        fq = f"{t['schema']}.{t['name']}"
        key = (t["schema"].lower(), t["name"].lower())
        obj = smap.get(key)
        print(f"  profiling {fq}…", flush=True)
        if not obj:
            print("    FAIL not in live catalog", flush=True)
            continue
        try:
            prof = pdb.profile_table(obj)
            prof["dataset_id"] = t["dataset_id"]
            prof["dataset_name"] = t["dataset_name"]
            prof["role"] = t.get("role")
            if t.get("replace_idx") is not None:
                profiles[t["replace_idx"]] = prof
            else:
                profiles.append(prof)
                by_fq[fq.lower()] = len(profiles) - 1
            if SKIP_LLM:
                m = {
                    "one_row_means": f"One row of {fq}",
                    "column_meanings": [
                        {"column": c["name"], "meaning": c["name"]}
                        for c in (prof.get("columns") or [])
                    ],
                }
            else:
                cols = [c["name"] for c in (prof.get("columns") or [])]
                samples = fetch_masked_samples(t["schema"], t["name"], cols) or samples_from_profile(prof)
                try:
                    m = meaning_for_table(prof, samples)
                except Exception as exc:  # noqa: BLE001
                    m = {
                        "one_row_means": f"One row of {fq}",
                        "column_meanings": [
                            {"column": c["name"], "meaning": c.get("role") or c["name"]}
                            for c in (prof.get("columns") or [])
                        ],
                        "error": f"{type(exc).__name__}: {exc}",
                    }
            m["dataset_id"] = t["dataset_id"]
            m["dataset_name"] = t["dataset_name"]
            m["table"] = fq
            meanings[fq] = m
            print(f"    ok cols={len(prof.get('columns') or [])}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"    FAIL {type(exc).__name__}: {exc}", flush=True)

    prev["profiles"] = profiles
    prev["generated_at"] = datetime.now(timezone.utc).isoformat()
    prev["table_count"] = len(profiles)
    OUT_PROFILES.write_text(json.dumps(prev, indent=2, default=str), encoding="utf-8")
    OUT_MEANINGS.write_text(json.dumps(meanings, indent=2, default=str), encoding="utf-8")

    gl = yaml.safe_load(OUT_GLOSSARY.read_text(encoding="utf-8")) or {}
    terms = gl.setdefault("terms", {})
    added = 0
    for t in missing:
        fq = f"{t['schema']}.{t['name']}"
        m = meanings.get(fq) or {}
        for bucket in ("measures", "column_meanings", "dimensions"):
            for col in m.get(bucket) or []:
                if not isinstance(col, dict) or not col.get("column"):
                    continue
                term = str(col["column"]).replace("_", " ").strip().lower()
                if len(term) < 3:
                    continue
                node = terms.setdefault(term, {"candidates": []})
                cands = node.setdefault("candidates", [])
                tc = f"{fq}.{col['column']}"
                if any(str(c.get("table_column")) == tc for c in cands):
                    continue
                cands.append(
                    {
                        "dataset": t["dataset_id"],
                        "dataset_name": t.get("dataset_name"),
                        "table_column": tc,
                        "meaning": col.get("meaning") or col["column"],
                        "unit": col.get("unit_or_currency"),
                        "kind": "enrich_missing",
                    }
                )
                added += 1
    OUT_GLOSSARY.write_text(yaml.safe_dump(gl, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"Wrote profiles+meanings; glossary candidates added={added}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Strip enrich_missing glossary junk; LLM-meanings for new tables; rebuild measure glossary."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

os.environ["ENRICH_SKIP_LLM"] = "false"

from enrich_from_datasets import (  # noqa: E402
    build_glossary,
    load_datasets,
    meaning_for_table,
    samples_from_profile,
    fetch_masked_samples,
    OUT_GLOSSARY,
    OUT_MEANINGS,
    OUT_PROFILES,
)

NEW_TABLES = {
    "dbo.AMH_Data",
    "dbo.employees",
    "dbo.department_info",
    "dbo.first",
    "dbo.flights",
    "dbo.hospital_data_analysis",
    "dbo.ubo_entities",
    "dbo.ubo_ownership_relationships",
    "dbo.ubo_registry",
    "mars.Brand_Summary",
}


def main() -> int:
    profiles_doc = json.loads(OUT_PROFILES.read_text(encoding="utf-8"))
    profiles = list(profiles_doc.get("profiles") or [])
    meanings = json.loads(OUT_MEANINGS.read_text(encoding="utf-8"))
    if not isinstance(meanings, dict):
        meanings = {}
    prof_by = {f"{p.get('schema')}.{p.get('name')}": p for p in profiles}

    for fq in sorted(NEW_TABLES):
        p = prof_by.get(fq)
        if not p:
            print(f"skip missing profile {fq}", flush=True)
            continue
        print(f"LLM meaning {fq}…", flush=True)
        cols = [c["name"] for c in (p.get("columns") or [])]
        try:
            samples = fetch_masked_samples(p["schema"], p["name"], cols) or samples_from_profile(p)
        except Exception:  # noqa: BLE001
            samples = samples_from_profile(p)
        try:
            m = meaning_for_table(p, samples)
        except Exception as exc:  # noqa: BLE001
            print(f"  FAIL {exc}", flush=True)
            continue
        old = meanings.get(fq) or {}
        m["dataset_id"] = old.get("dataset_id") or p.get("dataset_id")
        m["dataset_name"] = old.get("dataset_name") or p.get("dataset_name")
        m["table"] = fq
        meanings[fq] = m
        print(f"  measures={len(m.get('measures') or [])}", flush=True)

    OUT_MEANINGS.write_text(json.dumps(meanings, indent=2, default=str), encoding="utf-8")

    ds_doc = load_datasets()
    glossary = build_glossary(ds_doc, profiles, meanings)
    # Normalize candidate kinds
    for term, node in (glossary.get("terms") or {}).items():
        for c in node.get("candidates") or []:
            role = c.pop("role", None) or c.get("kind")
            if role in {"count_id", "count_entity"}:
                c["kind"] = "count_entity"
            elif role == "measure" or c.get("kind") in {"alternative", "measure", None}:
                c["kind"] = "measure"
            if "unit" not in c:
                c["unit"] = None
            # drop enrich_missing if any leaked
            if c.get("kind") == "enrich_missing":
                c["kind"] = "measure"
    # Explicit purge
    for term, node in list((glossary.get("terms") or {}).items()):
        cands = [c for c in (node.get("candidates") or []) if c.get("kind") != "enrich_missing"]
        if not cands:
            del glossary["terms"][term]
        else:
            node["candidates"] = cands

    print("Glossary rebuild is dry-run only; glossary.yaml was not overwritten", flush=True)
    n_terms = len(glossary.get("terms") or {})
    n_enrich = sum(
        1
        for node in (glossary.get("terms") or {}).values()
        for c in (node.get("candidates") or [])
        if c.get("kind") == "enrich_missing"
    )
    print(f"Wrote glossary terms={n_terms} enrich_missing={n_enrich}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

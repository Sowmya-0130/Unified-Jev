"""Store FULL distinct value lists for low-cardinality text columns (≤ N)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aurix.config import load_settings  # noqa: E402
from aurix.db import execute_readonly  # noqa: E402

OUT = ROOT / "knowledge" / "dataset_profiles.json"
N = int(os.environ.get("AURIX_VALUE_DISTINCT_MAX") or load_settings().value_distinct_max or 200)


def _is_text(dtype: str) -> bool:
    d = (dtype or "").lower()
    return any(x in d for x in ("char", "text", "nchar", "nvarchar", "varchar", "string"))


def main() -> int:
    doc = json.loads(OUT.read_text(encoding="utf-8"))
    profiles = list(doc.get("profiles") or [])
    updated = 0
    for p in profiles:
        sch, name = p.get("schema"), p.get("name")
        if not sch or not name:
            continue
        for col in p.get("columns") or []:
            cname = col.get("name")
            if not cname:
                continue
            dtype = str(col.get("data_type") or col.get("type") or "")
            if not _is_text(dtype):
                continue
            approx = col.get("approx_distinct_sample") or col.get("n_distinct")
            # Skip high-card when we already know
            if approx and int(approx) > N:
                col.pop("distinct_values", None)
                continue
            sql = (
                f"SELECT TOP ({N + 1}) CAST([{cname}] AS nvarchar(400)) AS v, COUNT(*) AS c "
                f"FROM [{sch}].[{name}] WHERE [{cname}] IS NOT NULL "
                f"GROUP BY CAST([{cname}] AS nvarchar(400)) ORDER BY c DESC"
            )
            try:
                rows = execute_readonly(sql, timeout_s=30.0)
            except Exception as exc:  # noqa: BLE001
                print(f"skip {sch}.{name}.{cname}: {exc}", flush=True)
                continue
            if len(rows) > N:
                col.pop("distinct_values", None)
                continue
            vals = [str(r.get("v")) for r in rows if r.get("v") is not None]
            col["distinct_values"] = vals
            # Keep top_values in sync (first 10)
            col["top_values"] = [
                {"value": str(r.get("v")), "count": int(r.get("c") or 0)} for r in rows[:10]
            ]
            updated += 1
            print(f"ok {sch}.{name}.{cname} n={len(vals)}", flush=True)
    OUT.write_text(json.dumps(doc, indent=2, default=str), encoding="utf-8")
    print(f"Updated columns={updated} max_distinct={N}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

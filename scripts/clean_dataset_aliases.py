"""Aliases = datasets.yaml aliases + id + name only. Never table names. No EXTRA in Python."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aurix.normalize import norm_key  # noqa: E402


def main() -> int:
    p = ROOT / "knowledge" / "datasets.yaml"
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    # table name -> datasets that own it
    owners: dict[str, set[str]] = {}
    for d in doc.get("datasets") or []:
        for t in d.get("tables") or []:
            owners.setdefault(norm_key(str(t.get("name") or "")), set()).add(d["id"])
    for d in doc.get("datasets") or []:
        base = [str(a) for a in (d.get("id"), d.get("name")) if a]
        for a in d.get("aliases") or []:
            o = owners.get(norm_key(a), set())
            if o and o != {d["id"]}:
                continue  # alias collides with another dataset's table name
            base.append(str(a))
        seen: set[str] = set()
        out: list[str] = []
        for a in base:
            k = norm_key(a)
            if not k or k in seen:
                continue
            seen.add(k)
            out.append(a)
        d["aliases"] = out
    p.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print("cleaned datasets", len(doc.get("datasets") or []))
    for d in doc.get("datasets") or []:
        print(f"{d['id']}: {d.get('aliases')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

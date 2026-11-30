"""Load knowledge/* ; rebuild indexes when files change. No hardcoded dataset names."""
from __future__ import annotations

import json
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from aurix.config import Settings, load_settings

_GUESS_RE = re.compile(r"\s*\(guess\s*[—\-]\s*verify\)\s*", re.I)


def strip_guess(text: str) -> str:
    return _GUESS_RE.sub(" ", text or "").strip()


@dataclass
class Knowledge:
    settings: Settings
    datasets: dict[str, Any] = field(default_factory=dict)
    glossary: dict[str, Any] = field(default_factory=dict)
    descriptions: dict[str, Any] = field(default_factory=dict)
    profiles: list[dict[str, Any]] = field(default_factory=list)
    meanings: dict[str, Any] = field(default_factory=dict)
    mtimes: dict[str, float] = field(default_factory=dict)
    _embed_cache: dict[str, list[float]] = field(default_factory=dict)
    table_cards: list[dict[str, Any]] = field(default_factory=list)

    def dataset_list(self) -> list[dict[str, Any]]:
        return list(self.datasets.get("datasets") or [])

    def dataset_by_id(self, ds_id: str) -> dict[str, Any] | None:
        for d in self.dataset_list():
            if d.get("id") == ds_id:
                return d
        return None

    def is_internal(self, ds_id: str) -> bool:
        d = self.dataset_by_id(ds_id)
        return bool(d and (d.get("internal") or d.get("exclude_from_answers")))

    def tables_for_dataset(self, ds_id: str) -> list[dict[str, Any]]:
        d = self.dataset_by_id(ds_id) or {}
        excluded: set[str] = set()
        for fam in d.get("clone_families") or []:
            for ex in fam.get("excluded") or []:
                excluded.add(str(ex).lower())
        out = []
        for t in d.get("tables") or []:
            key = f"{t.get('schema')}.{t.get('name')}".lower()
            if key in excluded:
                continue
            out.append(t)
        return out

    def allowed_table_keys(self, ds_id: str) -> set[str]:
        return {f"{t['schema']}.{t['name']}".lower() for t in self.tables_for_dataset(ds_id)}

    def named_dataset_in_question(self, question: str) -> str | None:
        """If the question explicitly names a dataset (id or display name), return its id."""
        q = (question or "").lower()
        hits: list[tuple[int, str]] = []
        for d in self.dataset_list():
            if self.is_internal(d["id"]):
                continue
            for label in filter(None, [d.get("id"), d.get("name")]):
                lab = str(label).lower()
                if len(lab) >= 3 and lab in q:
                    hits.append((len(lab), d["id"]))
        if not hits:
            return None
        hits.sort(reverse=True)
        return hits[0][1]

    def glossary_candidates(self, term: str) -> list[dict[str, Any]]:
        node = (self.glossary.get("terms") or {}).get(term) or {}
        return list(node.get("candidates") or [])

    def ambiguous_terms(self, question: str) -> list[str]:
        q = (question or "").lower()
        terms = []
        for term in (self.glossary.get("terms") or {}):
            if len(term) < 3:
                continue
            if re.search(rf"\b{re.escape(term)}\b", q):
                cands = self.glossary_candidates(term)
                ds = {c.get("dataset") for c in cands if c.get("dataset")}
                if len(ds) > 1:
                    terms.append(term)
        # longer terms first
        terms.sort(key=len, reverse=True)
        return terms

    def profile_for(self, schema: str, name: str) -> dict[str, Any] | None:
        key = f"{schema}.{name}".lower()
        for p in self.profiles:
            if f"{p.get('schema')}.{p.get('name')}".lower() == key:
                return p
        return None

    def meaning_for(self, schema: str, name: str) -> dict[str, Any]:
        return self.meanings.get(f"{schema}.{name}") or {}

    def build_table_card(self, schema: str, name: str, ds_id: str) -> str:
        meaning = self.meaning_for(schema, name)
        prof = self.profile_for(schema, name) or {}
        lines = [
            f"TABLE {schema}.{name} dataset={ds_id} rows≈{prof.get('row_count')}",
            f"one_row: {strip_guess(str(meaning.get('one_row_means') or ''))}",
        ]
        for col in prof.get("columns") or []:
            cname = col.get("name")
            dtype = col.get("data_type") or col.get("type")
            flags = []
            if col.get("text_as_number") or col.get("numeric_as_text"):
                flags.append("text-as-number")
            if col.get("text_as_date") or col.get("date_as_text"):
                flags.append("text-as-date")
            cm = ""
            for bucket in ("column_meanings", "measures", "dimensions"):
                for m in meaning.get(bucket) or []:
                    if isinstance(m, dict) and m.get("column") == cname:
                        cm = strip_guess(str(m.get("meaning") or ""))
                        unit = m.get("unit_or_currency")
                        if unit:
                            cm += f" unit={unit}"
                        break
            flag_s = f" [{','.join(flags)}]" if flags else ""
            lines.append(f"- {cname} ({dtype}){flag_s}: {cm}")
        return "\n".join(lines)

    def cards_for_dataset(self, ds_id: str, question: str, k: int) -> list[str]:
        cards = []
        for t in self.tables_for_dataset(ds_id):
            card = self.build_table_card(t["schema"], t["name"], ds_id)
            cards.append(card)
        # rank by lexical overlap with question (no hardcoded names)
        q_toks = set(re.findall(r"[a-z0-9_]+", (question or "").lower()))
        scored = []
        for c in cards:
            c_toks = set(re.findall(r"[a-z0-9_]+", c.lower()))
            scored.append((len(q_toks & c_toks), c))
        scored.sort(key=lambda x: -x[0])
        return [c for _, c in scored[:k]]

    def currency_for(self, ds_id: str) -> str | None:
        return (self.descriptions.get("datasets") or {}).get(ds_id, {}).get("currency")

    def doc_sources(self) -> list[dict[str, Any]]:
        """Document retrieval sources declared in datasets.yaml."""
        out = []
        for d in self.dataset_list():
            if d.get("docs_index"):
                out.append({"kind": "search_index", "index": d["docs_index"], "dataset": d["id"]})
            for dt in d.get("doc_tables") or []:
                out.append(
                    {
                        "kind": "sql_table",
                        "schema": dt.get("schema"),
                        "name": dt.get("name"),
                        "dataset": d["id"],
                    }
                )
        return out

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Azure embeddings; empty list on failure (caller falls back to lexical)."""
        if not texts:
            return []
        try:
            from openai import AzureOpenAI
            from API_unified import (
                AZURE_OPENAI_API_BASE,
                AZURE_OPENAI_API_KEY,
                AZURE_OPENAI_API_VERSION,
                AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
            )

            client = AzureOpenAI(
                api_key=AZURE_OPENAI_API_KEY,
                api_version=AZURE_OPENAI_API_VERSION,
                azure_endpoint=(AZURE_OPENAI_API_BASE or "").rstrip("/"),
            )
            dep = AZURE_OPENAI_EMBEDDING_DEPLOYMENT
            resp = client.embeddings.create(model=dep, input=texts)
            return [list(item.embedding) for item in resp.data]
        except Exception:  # noqa: BLE001
            return []


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


_KB: Knowledge | None = None


def _mtimes(settings: Settings) -> dict[str, float]:
    out = {}
    for name in (
        "datasets.yaml",
        "glossary.yaml",
        "descriptions.yaml",
        "dataset_profiles.json",
        "table_meanings.json",
    ):
        p = settings.knowledge_dir / name
        out[name] = p.stat().st_mtime if p.is_file() else 0.0
    return out


def load_knowledge(*, force: bool = False) -> Knowledge:
    global _KB
    settings = load_settings()
    mt = _mtimes(settings)
    if _KB is not None and not force and _KB.mtimes == mt:
        return _KB
    kd = settings.knowledge_dir
    ds = yaml.safe_load((kd / "datasets.yaml").read_text(encoding="utf-8")) or {}
    gl = yaml.safe_load((kd / "glossary.yaml").read_text(encoding="utf-8")) or {}
    desc = yaml.safe_load((kd / "descriptions.yaml").read_text(encoding="utf-8")) or {}
    profiles_doc = json.loads((kd / "dataset_profiles.json").read_text(encoding="utf-8"))
    meanings = json.loads((kd / "table_meanings.json").read_text(encoding="utf-8"))
    kb = Knowledge(
        settings=settings,
        datasets=ds,
        glossary=gl,
        descriptions=desc,
        profiles=list(profiles_doc.get("profiles") or []),
        meanings=meanings if isinstance(meanings, dict) else {},
        mtimes=mt,
    )
    _KB = kb
    return kb

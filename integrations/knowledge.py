"""Load knowledge/* ; rebuild indexes when files change. No hardcoded dataset names."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

import yaml

from core.config import Settings, load_settings
from core.normalize import norm_text, singular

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
    _vo_cache: dict[str, set[str]] | None = None
    _active_metadata_segments: dict[str, list[str]] | None = None
    _metadata_term_owners: dict[str, set[str]] | None = None
    _metadata_phrase_owners: dict[frozenset[str], set[str]] | None = None
    _metadata_identifier_term_owners: dict[str, set[str]] | None = None
    _metadata_identifier_phrase_owners: dict[frozenset[str], set[str]] | None = None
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

    def active_metadata_segments(self) -> dict[str, list[str]]:
        """Metadata text segments for active datasets, including table/column meanings."""
        cached = self._active_metadata_segments
        if cached is not None:
            return cached
        segments: dict[str, list[str]] = {}
        for d in self.dataset_list():
            ds_id = str(d.get("id") or "")
            if not ds_id or self.is_internal(ds_id):
                continue
            parts: list[str] = []
            for table in self.tables_for_dataset(ds_id):
                schema, name = str(table.get("schema") or ""), str(table.get("name") or "")
                parts.extend((schema, name, f"{schema}.{name}"))
                parts.extend(self.columns_for_table(schema, name))
                meaning = self.meaning_for(schema, name)
                parts.append(str(meaning.get("one_row_means") or ""))
                for bucket in ("measures", "dimensions", "column_meanings"):
                    for item in meaning.get(bucket) or []:
                        if isinstance(item, dict):
                            parts.extend(str(item.get(key) or "") for key in ("column", "meaning"))
            segments[ds_id] = [norm_text(part) for part in parts if norm_text(part)]
        self._active_metadata_segments = segments
        return segments

    def metadata_dataset_match(self, question: str) -> str | None:
        """Resolve a dataset only when a query term uniquely matches active metadata."""
        owners = self._metadata_term_owners
        phrase_owners = self._metadata_phrase_owners
        identifier_term_owners = self._metadata_identifier_term_owners
        identifier_phrase_owners = self._metadata_identifier_phrase_owners
        if (
            owners is None
            or phrase_owners is None
            or identifier_term_owners is None
            or identifier_phrase_owners is None
        ):
            owners = {}
            phrase_owners = {}
            identifier_term_owners = {}
            identifier_phrase_owners = {}

            def add_phrases(
                target: dict[frozenset[str], set[str]], ds_id: str, text: str
            ) -> None:
                tokens = [
                    singular(token)
                    for token in norm_text(text).split()
                    if len(token) >= 3
                ]
                for size in (2, 3):
                    for i in range(len(tokens) - size + 1):
                        phrase = frozenset(tokens[i : i + size])
                        if len(phrase) == size:
                            target.setdefault(phrase, set()).add(ds_id)

            for ds_id, segments in self.active_metadata_segments().items():
                for segment in segments:
                    tokens = segment.split()
                    for token in set(singular(t) for t in tokens if len(t) >= 3):
                        owners.setdefault(token, set()).add(ds_id)
                    add_phrases(phrase_owners, ds_id, segment)
            for d in self.dataset_list():
                ds_id = str(d.get("id") or "")
                if not ds_id or self.is_internal(ds_id):
                    continue
                identifiers: list[str] = []
                for table in self.tables_for_dataset(ds_id):
                    schema, name = str(table.get("schema") or ""), str(table.get("name") or "")
                    identifiers.extend((schema, name, f"{schema}.{name}"))
                    identifiers.extend(
                        self.columns_for_table(schema, name)
                    )
                for identifier in identifiers:
                    for token in norm_text(identifier).split():
                        token = singular(token)
                        if len(token) >= 3:
                            identifier_term_owners.setdefault(token, set()).add(ds_id)
                    add_phrases(identifier_phrase_owners, ds_id, identifier)
            self._metadata_term_owners = owners
            self._metadata_phrase_owners = phrase_owners
            self._metadata_identifier_term_owners = identifier_term_owners
            self._metadata_identifier_phrase_owners = identifier_phrase_owners

        query_terms = {
            singular(token)
            for token in norm_text(question).split()
            if len(token) >= 3
        }
        identifier_matches: set[str] = set()
        has_ambiguous_identifier_match = False
        identifier_match_sets = [
            identifier_term_owners[token]
            for token in query_terms
            if token in identifier_term_owners
        ] + [
            identifier_phrase_owners[phrase]
            for phrase in identifier_phrase_owners
            if phrase <= query_terms
        ]
        for candidates in identifier_match_sets:
            if len(candidates) == 1:
                identifier_matches.update(candidates)
            elif candidates:
                has_ambiguous_identifier_match = True
        if identifier_matches:
            return next(iter(identifier_matches)) if len(identifier_matches) == 1 else None
        if has_ambiguous_identifier_match:
            return None

        unique_owners = {
            next(iter(owners[token]))
            for token in query_terms
            if token in owners and len(owners[token]) == 1
        }
        unique_owners.update(
            next(iter(phrase_owners[phrase]))
            for phrase in phrase_owners
            if phrase <= query_terms and len(phrase_owners[phrase]) == 1
        )
        return next(iter(unique_owners)) if len(unique_owners) == 1 else None

    def allowed_table_keys(self, ds_id: str) -> set[str]:
        return {f"{t['schema']}.{t['name']}".lower() for t in self.tables_for_dataset(ds_id)}

    def dataset_for_table(self, schema: str, name: str) -> str | None:
        key = f"{schema}.{name}".lower()
        for ds in self.dataset_list():
            if ds.get("internal") or ds.get("exclude_from_answers"):
                continue
            if key in {f"{t.get('schema')}.{t.get('name')}".lower() for t in ds.get("tables") or []}:
                return str(ds.get("id") or "")
        return None

    def columns_for_table(self, schema: str, name: str) -> list[str]:
        prof = self.profile_for(schema, name) or {}
        cols = [str(c.get("name") or "") for c in (prof.get("columns") or []) if c.get("name")]
        if cols:
            return cols
        # Fall back to meanings keys
        meaning = self.meaning_for(schema, name)
        out: list[str] = []
        for bucket in ("column_meanings", "measures", "dimensions"):
            for m in meaning.get(bucket) or []:
                if isinstance(m, dict) and m.get("column"):
                    out.append(str(m["column"]))
        return out

    def _resolve_table_token(self, ds_id: str, token: str) -> str | None:
        token = token.strip().strip("[]").lower()
        allowed = self.allowed_table_keys(ds_id)
        if token in allowed:
            return token
        matches = [a for a in allowed if a.endswith("." + token) or a.split(".")[-1] == token]
        return matches[0] if len(matches) == 1 else (matches[0] if matches else None)

    def allowed_joins(self, ds_id: str) -> set[frozenset[str]]:
        """Undirected table pairs allowed by join_proof (≥95%) or shared key-like columns."""
        pairs: set[frozenset[str]] = set()
        d = self.dataset_by_id(ds_id) or {}
        join_re = re.compile(
            r"([\w \[\]-]+)\.([\w \[\]-]+)\s*(?:→|->)\s*([\w \[\]-]+)\.([\w \[\]-]+)[^%]*=?\s*(\d+(?:\.\d+)?)\s*%",
            re.I,
        )
        for line in d.get("join_proof") or []:
            m = join_re.search(str(line))
            if not m:
                continue
            pct = float(m.group(5))
            if pct < 95.0:
                continue
            left = self._resolve_table_token(ds_id, m.group(1))
            right = self._resolve_table_token(ds_id, m.group(3))
            if left and right and left != right:
                pairs.add(frozenset({left, right}))
        # Inferred: shared key-like column names within the dataset
        tables = self.tables_for_dataset(ds_id)
        col_maps: list[tuple[str, set[str]]] = []
        for t in tables:
            key = f"{t['schema']}.{t['name']}".lower()
            cols = {c.lower() for c in self.columns_for_table(t["schema"], t["name"])}
            keyish = {c for c in cols if c.endswith("_id") or c.endswith("id") or c.endswith("_name") or c == "name"}
            col_maps.append((key, keyish or cols))
        for i, (a, ca) in enumerate(col_maps):
            for b, cb in col_maps[i + 1 :]:
                if ca & cb:
                    pairs.add(frozenset({a, b}))
        # Proof-backed column keys (>=95%) always allow their table pair.
        for k in self.allowed_join_keys(ds_id):
            if k.get("ok"):
                pairs.add(frozenset({k["left"], k["right"]}))
        return pairs

    def allowed_join_keys(self, ds_id: str) -> list[dict[str, Any]]:
        """Column-level join keys: join_proof lines (with match %) + shared key-like columns.

        Each item: {left, left_col, right, right_col, pct, ok}. ok=False marks a weak link
        (match < 95%) that must NOT be used as a join (use the column directly instead).
        """
        out: list[dict[str, Any]] = []
        seen: set[frozenset] = set()

        def _orig(table_key: str, col: str) -> str:
            sch, name = table_key.split(".", 1)
            for c in self.columns_for_table(sch, name):
                if c.lower() == col.lower():
                    return c
            return col

        def add(lt: str, lc: str, rt: str, rc: str, pct: float | None, ok: bool) -> None:
            key = frozenset({(lt, lc.lower()), (rt, rc.lower())})
            if lt == rt or key in seen:
                return
            seen.add(key)
            out.append({
                "left": lt, "left_col": _orig(lt, lc), "right": rt, "right_col": _orig(rt, rc),
                "pct": pct, "ok": ok,
            })

        d = self.dataset_by_id(ds_id) or {}
        join_re = re.compile(
            r"([\w \[\]-]+)\.([\w \[\]-]+)\s*(?:→|->)\s*([\w \[\]-]+)\.([\w \[\]-]+)[^%]*?(\d+(?:\.\d+)?)\s*%",
            re.I,
        )
        for line in d.get("join_proof") or []:
            m = join_re.search(str(line))
            if not m:
                continue
            left = self._resolve_table_token(ds_id, m.group(1))
            right = self._resolve_table_token(ds_id, m.group(3))
            if left and right:
                pct = float(m.group(5))
                add(left, m.group(2).strip().strip("[]"), right, m.group(4).strip().strip("[]"),
                    pct, pct >= 95.0)
        tables = self.tables_for_dataset(ds_id)
        cols_by: list[tuple[str, dict[str, str]]] = []
        for t in tables:
            key = f"{t['schema']}.{t['name']}".lower()
            cols_by.append((key, {c.lower(): c for c in self.columns_for_table(t["schema"], t["name"])}))
        for i, (a, ca) in enumerate(cols_by):
            for b, cb in cols_by[i + 1:]:
                for low in set(ca) & set(cb):
                    if (low.endswith("id") or low.endswith("_code") or low.endswith("_key")
                            or low.endswith("_name") or low == "name"):
                        add(a, ca[low], b, cb[low], None, True)
                # parent.id = child.<parent>_id  (e.g. category.id = products.category_id)
                for (pk, pcols), (ck, ccols) in (((a, ca), (b, cb)), ((b, cb), (a, ca))):
                    if "id" in pcols:
                        stem = pk.split(".", 1)[1].rstrip("s")
                        for cand in (f"{stem}_id", f"{stem}id"):
                            if cand in ccols:
                                add(pk, pcols["id"], ck, ccols[cand], None, True)
        return out

    def column_type(self, table_key: str, column: str) -> str:
        """Profiled SQL type of schema.table.column ('' when unknown)."""
        tk = table_key.lower()
        col = column.lower()
        for p in self.profiles:
            if f"{p.get('schema')}.{p.get('name')}".lower() == tk:
                for c in p.get("columns") or []:
                    if str(c.get("name") or "").lower() == col:
                        return str(c.get("type") or c.get("data_type") or "").lower()
        return ""

    def _column_stored_values(self, col: dict[str, Any]) -> list[str]:
        """top_values + examples + full distinct_values lists."""
        out: list[str] = []
        seen: set[str] = set()
        for tv in col.get("top_values") or []:
            val = str(tv.get("value") if isinstance(tv, dict) else tv)
            if val and val.lower() not in seen:
                seen.add(val.lower())
                out.append(val)
        for ex in col.get("examples") or []:
            val = str(ex)
            if val and val.lower() not in seen:
                seen.add(val.lower())
                out.append(val)
        for dv in col.get("distinct_values") or col.get("all_values") or []:
            val = str(dv.get("value") if isinstance(dv, dict) else dv)
            if val and val.lower() not in seen:
                seen.add(val.lower())
                out.append(val)
        return out

    def stored_values_for_dataset(self, ds_id: str) -> set[str]:
        vals: set[str] = set()
        for t in self.tables_for_dataset(ds_id):
            prof = self.profile_for(t["schema"], t["name"]) or {}
            for col in prof.get("columns") or []:
                for v in self._column_stored_values(col):
                    vals.add(v.lower())
        return vals

    def value_resolve(self, question: str, ds_id: str) -> list[dict[str, str]]:
        """Map question literals to stored profile values (exact or partial → LIKE)."""
        q = question or ""
        hits: list[dict[str, str]] = []
        literals = re.findall(
            r"'([^']+)'|\"([^\"]+)\"|\b([A-Z][A-Za-z0-9_-]{2,})\b|\b([A-Za-z]*\d{2,}[A-Za-z0-9_-]*)\b",
            q,
        )
        cands = []
        for tup in literals:
            for g in tup:
                if g and len(g) >= 2:
                    cands.append(g)
        for m in re.finditer(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", q):
            cands.append(m.group(1))
        seen: set[str] = set()
        for lit in cands:
            low = lit.lower()
            if low in seen or low in {"how", "what", "the", "for", "and"}:
                continue
            seen.add(low)
            for t in self.tables_for_dataset(ds_id):
                prof = self.profile_for(t["schema"], t["name"]) or {}
                for col in prof.get("columns") or []:
                    cname = str(col.get("name") or "")
                    for val in self._column_stored_values(col):
                        if val.lower() == low:
                            hits.append(
                                {
                                    "literal": lit,
                                    "stored": val,
                                    "match": "exact",
                                    "table": f"{t['schema']}.{t['name']}",
                                    "column": cname,
                                }
                            )
                        elif len(lit) >= 4 and lit.lower() in val.lower():
                            hits.append(
                                {
                                    "literal": lit,
                                    "stored": val,
                                    "match": "partial",
                                    "table": f"{t['schema']}.{t['name']}",
                                    "column": cname,
                                }
                            )
        return hits[:24]

    def _glossary_multi_ds_terms(self) -> set[str]:
        """Term keys that span >1 dataset — noisy as dataset-name binders."""
        out: set[str] = set()
        for term, node in (self.glossary.get("terms") or {}).items():
            ds = {
                c.get("dataset")
                for c in (node.get("candidates") or [])
                if c.get("dataset") and not self.is_internal(str(c.get("dataset")))
            }
            if len(ds) > 1:
                out.add(str(term).lower())
        return out

    def named_dataset_in_question(self, question: str) -> str | None:
        """If the question explicitly names a dataset (id, name, or id-token), return its id.

        Tokens come from dataset *ids* (and full-name substrings), not free name words,
        so generic measure words that appear inside an id do not steal the bind.
        Shared id-tokens disambiguate via label overlap and glossary candidate
        intersection with other question terms.
        """
        q = (question or "").lower()
        hits: list[tuple[int, str]] = []
        token_owners: dict[str, set[str]] = {}
        ds_labels: dict[str, str] = {}
        noisy = self._glossary_multi_ds_terms()
        for d in self.dataset_list():
            if self.is_internal(d["id"]):
                continue
            ds_id = str(d["id"])
            name = str(d.get("name") or "")
            ds_labels[ds_id] = f"{ds_id} {name}".lower()
            for lab in filter(None, [ds_id, name.lower()]):
                if len(lab) >= 3 and lab in q:
                    hits.append((len(lab), ds_id))
            # id segments only (≥3) — ignore prose in display names
            for tok in re.findall(r"[a-z0-9_]{3,}", ds_id.lower()):
                token_owners.setdefault(tok, set()).add(ds_id)
            for seg in ds_id.lower().split("_"):
                if len(seg) >= 3:
                    token_owners.setdefault(seg, set()).add(ds_id)
        q_toks = set(re.findall(r"[a-z0-9_]{3,}", q))
        for tok, owners in token_owners.items():
            if tok in noisy:
                continue
            if not re.search(rf"\b{re.escape(tok)}\b", q):
                continue
            if len(owners) == 1:
                hits.append((len(tok) + 2, next(iter(owners))))  # prefer id-token binds
                continue
            scored: list[tuple[int, str]] = []
            for ds_id in owners:
                label_toks = set(re.findall(r"[a-z0-9_]{3,}", ds_labels.get(ds_id, "")))
                overlap = (q_toks & label_toks) - {tok}
                scored.append((len(overlap), ds_id))
            scored.sort(reverse=True)
            if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
                hits.append((len(tok) + scored[0][0], scored[0][1]))
                continue
            # Glossary assist: intersection of shared owners with term candidates
            for term in sorted(
                (t for t in (self.glossary.get("terms") or {}) if len(t) >= 3 and re.search(rf"\b{re.escape(t)}\b", q)),
                key=len,
                reverse=True,
            ):
                cand_ds = {
                    str(c.get("dataset"))
                    for c in self.glossary_candidates(term)
                    if c.get("dataset") and not self.is_internal(str(c["dataset"]))
                } & owners
                if len(cand_ds) == 1:
                    hits.append((len(tok) + len(term), next(iter(cand_ds))))
                    break
        if not hits:
            return None
        hits.sort(reverse=True)
        best = hits[0][0]
        winners = {ds for sc, ds in hits if sc == best}
        if len(winners) == 1:
            return next(iter(winners))
        all_ds = {ds for _, ds in hits}
        return next(iter(all_ds)) if len(all_ds) == 1 else None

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
        key = f"{schema}.{name}"
        if key in self.meanings:
            return self.meanings[key] or {}
        # case-insensitive fallback
        low = key.lower()
        for k, v in self.meanings.items():
            if str(k).lower() == low and isinstance(v, dict):
                return v
        return {}

    def _table_role(self, ds_id: str, schema: str, name: str) -> str:
        for t in self.tables_for_dataset(ds_id):
            if str(t.get("schema")).lower() == schema.lower() and str(t.get("name")).lower() == name.lower():
                return str(t.get("role") or "fact").lower()
        return "fact"

    def build_table_card(self, schema: str, name: str, ds_id: str) -> str:
        meaning = self.meaning_for(schema, name)
        prof = self.profile_for(schema, name) or {}
        role = self._table_role(ds_id, schema, name)
        lines = [
            f"TABLE {schema}.{name} dataset={ds_id} role={role} rows≈{prof.get('row_count')}",
            f"one_row: {strip_guess(str(meaning.get('one_row_means') or ''))}",
        ]
        if role in {"sample", "sim", "agg"}:
            lines.append(
                f"NOTE: role={role} — prefer role=fact for dataset-level totals unless the question asks for this table."
            )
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
                        if unit and "guess" not in str(unit).lower():
                            cm += f" unit={unit}"
                        break
            flag_s = f" [{','.join(flags)}]" if flags else ""
            lines.append(f"- {cname} ({dtype}){flag_s}: {cm}")
        return "\n".join(lines)

    def cards_for_dataset(
        self, ds_id: str, question: str, k: int, pinned: list[str] | None = None
    ) -> list[str]:
        """Rank table cards by meaning similarity + glossary candidate kind; demote sample/sim by role."""
        pinned_l = {p.lower() for p in (pinned or [])}
        q_vec = self.embed_cached(question) if question else []
        scored: list[tuple[float, int, str, str]] = []
        # Glossary preferred table_columns for terms in the question
        q_low = (question or "").lower()
        preferred_tcs: set[str] = set()
        for term, node in (self.glossary.get("terms") or {}).items():
            if len(term) < 3:
                continue
            if not re.search(rf"\b{re.escape(term)}\b", q_low):
                continue
            for c in node.get("candidates") or []:
                if str(c.get("dataset")) != ds_id:
                    continue
                if c.get("kind") not in {None, "measure", "count_entity", "alternative"}:
                    continue
                tc = str(c.get("table_column") or "").lower()
                if tc:
                    preferred_tcs.add(tc)
                    # also bare column name
                    if "." in tc:
                        preferred_tcs.add(tc.rsplit(".", 1)[-1])
        for t in self.tables_for_dataset(ds_id):
            role = str(t.get("role") or "fact").lower()
            role_bonus = 0.0
            if role == "fact":
                role_bonus = 0.15
            elif role in {"sample", "sim"}:
                role_bonus = -0.35
            elif role == "agg":
                role_bonus = -0.05
            card = self.build_table_card(t["schema"], t["name"], ds_id)
            blob = self.table_blob(t["schema"], t["name"], ds_id)
            if q_vec:
                m_vec = self.embed([blob])[0]
                sim = cosine(q_vec, m_vec) if m_vec else 0.0
            else:
                sim = _lexical_overlap(question, blob)
            # Boost tables that hold preferred glossary measure columns
            fq = f"{t['schema']}.{t['name']}".lower()
            key = f"{t['schema']}.{t['name']}".lower()
            if any(tc.startswith(fq + ".") or tc in {
                c.lower() for c in self.columns_for_table(t["schema"], t["name"])
            } for tc in preferred_tcs):
                sim += 0.25
            scored.append((sim + role_bonus, int(t.get("rows") or 0), card, key))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        first = [c for s, r, c, key in scored if key in pinned_l]
        rest = [c for s, r, c, key in scored if key not in pinned_l]
        return (first + rest)[: max(k, len(first))]

    def precompute_dataset_embeddings(self) -> int:
        """Embed every non-internal dataset blob; return count cached."""
        ds_ids = [d["id"] for d in self.dataset_list() if not self.is_internal(d["id"])]
        blobs = [self.dataset_blob(ds) for ds in ds_ids]
        vecs = self.embed(blobs) if blobs else []
        n = 0
        for i, ds in enumerate(ds_ids):
            if i < len(vecs) and vecs[i]:
                self._embed_cache[f"ds::{ds}"] = vecs[i]
                n += 1
        return n

    def table_blob(self, schema: str, name: str, ds_id: str) -> str:
        meaning = self.meaning_for(schema, name)
        blob = strip_guess(
            f"{meaning.get('one_row_means') or ''} "
            + " ".join(
                str(m.get("meaning") or "")
                for bucket in ("measures", "dimensions", "column_meanings")
                for m in (meaning.get(bucket) or [])
                if isinstance(m, dict)
            )
        )
        return (blob or self.build_table_card(schema, name, ds_id))[:800]

    @staticmethod
    def glossary_cand_text(c: dict) -> str:
        return f"{c.get('table_column')}: {strip_guess(str(c.get('meaning') or ''))}"

    def precompute_all_embeddings(self) -> dict[str, int]:
        tables = [
            self.table_blob(t["schema"], t["name"], d["id"])
            for d in self.dataset_list() if not self.is_internal(d["id"])
            for t in self.tables_for_dataset(d["id"])
        ]
        gl = list(dict.fromkeys(
            self.glossary_cand_text(c)
            for node in (self.glossary.get("terms") or {}).values()
            for c in (node.get("candidates") or [])
        ))
        n_ds = self.precompute_dataset_embeddings()
        n_t = sum(1 for v in self.embed(tables) if v)
        n_g = sum(1 for v in self.embed(gl) if v)
        return {"datasets": n_ds, "tables": n_t, "glossary": n_g}

    def currency_for(self, ds_id: str) -> str | None:
        raw = (self.descriptions.get("datasets") or {}).get(ds_id, {}).get("currency")
        if raw is None or str(raw).strip() == "" or str(raw).lower() in {"null", "none", "unknown"}:
            return None
        return str(raw).strip()

    def known_unit(self, ds_id: str | None, table_column: str | None = None) -> str | None:
        """Unit only when descriptions.yaml or glossary documents it (never guesses)."""
        if ds_id:
            cur = self.currency_for(ds_id)
            if cur:
                return cur
        if not table_column:
            return None
        for _term, node in (self.glossary.get("terms") or {}).items():
            for c in node.get("candidates") or []:
                if str(c.get("table_column") or "").lower() != str(table_column).lower():
                    continue
                if ds_id and str(c.get("dataset") or "") != ds_id:
                    continue
                unit = c.get("label_unit") or c.get("unit")
                if not unit:
                    continue
                if "guess" in str(unit).lower():
                    continue
                u = strip_guess(str(unit))
                if not u or u.lower() in {"unknown", "currency"}:
                    continue
                return u
        return None

    def dataset_aliases(self, ds_id: str) -> list[str]:
        """Aliases = yaml aliases + id + name only (never table names)."""
        d = self.dataset_by_id(ds_id) or {}
        out = [str(a) for a in (d.get("aliases") or [])]
        out.extend([str(d.get("id") or ""), str(d.get("name") or "")])
        seen: set[str] = set()
        uniq: list[str] = []
        for a in out:
            key = a.strip().lower()
            if len(key) < 2 or key in seen:
                continue
            seen.add(key)
            uniq.append(a.strip())
        return uniq

    def dataset_blob(self, ds_id: str) -> str:
        d = self.dataset_by_id(ds_id) or {}
        aliases = self.dataset_aliases(ds_id)
        parts = [
            str(d.get("id") or ""),
            str(d.get("name") or ""),
            "aliases: " + ", ".join(aliases),
            str(d.get("description") or ""),
            str(d.get("answers") or ""),
        ]
        for t in self.tables_for_dataset(ds_id)[:6]:
            parts.append(self.build_table_card(t["schema"], t["name"], ds_id)[:800])
        return "\n".join(parts)

    def _value_owners(self) -> dict[str, set[str]]:
        cache = getattr(self, "_vo_cache", None)
        if cache is not None:
            return cache
        from core.normalize import norm_text
        owners: dict[str, set[str]] = {}
        for d in self.dataset_list():
            if self.is_internal(d["id"]):
                continue
            for t in self.tables_for_dataset(d["id"]):
                prof = self.profile_for(t["schema"], t["name"]) or {}
                for col in prof.get("columns") or []:
                    for v in self._column_stored_values(col):
                        nv = norm_text(v)
                        if nv:
                            owners.setdefault(nv, set()).add(d["id"])
        object.__setattr__(self, "_vo_cache", owners)
        return owners

    def value_index_hits(self, question: str) -> dict[str, float]:
        """Boost only for distinctive stored values that appear as a whole phrase:
        >=4 chars, not numeric, owned by exactly one dataset, not a glossary term."""
        from core.normalize import norm_text
        words = norm_text(question).split()
        grams = {" ".join(words[i:i + n]) for n in range(1, 5) for i in range(len(words) - n + 1)}
        gl_terms = {norm_text(t) for t in (self.glossary.get("terms") or {})}
        gl_words = {w for t in gl_terms for w in t.split()}
        owners = self._value_owners()
        boosts: dict[str, float] = {}
        for g in grams:
            dss = owners.get(g)
            if (
                not dss
                or len(dss) != 1
                or len(g) < 4
                or g in gl_terms
                or g in gl_words
                or g.replace(" ", "").isdigit()
            ):
                continue
            ds = next(iter(dss))
            boosts[ds] = min(0.45, boosts.get(ds, 0.0) + 0.15)
        return boosts

    def warm_routing_indexes(self) -> None:
        self.active_metadata_segments()
        self._value_owners()

    def rank_datasets_for_question(
        self, question: str, *, candidates: set[str] | None = None
    ) -> list[tuple[str, float]]:
        from core.trace import get_trace

        tr = get_trace()
        tr.stage_begin("embeddings")
        ds_ids = [
            d["id"]
            for d in self.dataset_list()
            if not self.is_internal(d["id"]) and (candidates is None or d["id"] in candidates)
        ]
        if not ds_ids:
            tr.stage_end("embeddings")
            return []
        q_vec = self.embed_cached(question)
        blobs = [self.dataset_blob(ds) for ds in ds_ids]
        d_vecs: list[list[float]] = []
        missing_idx: list[int] = []
        for i, ds in enumerate(ds_ids):
            cached = self._embed_cache.get(f"ds::{ds}")
            if cached:
                d_vecs.append(cached)
            else:
                d_vecs.append([])
                missing_idx.append(i)
        if missing_idx:
            fresh = self.embed([blobs[i] for i in missing_idx])
            for j, i in enumerate(missing_idx):
                if j < len(fresh) and fresh[j]:
                    self._embed_cache[f"ds::{ds_ids[i]}"] = fresh[j]
                    d_vecs[i] = fresh[j]
        boosts = self.value_index_hits(question)
        scored: list[tuple[str, float]] = []
        for i, ds in enumerate(ds_ids):
            if q_vec and d_vecs[i]:
                sim = cosine(q_vec, d_vecs[i])
            else:
                sim = _lexical_overlap(question, blobs[i])
            scored.append((ds, float(sim) + boosts.get(ds, 0.0)))
        scored.sort(key=lambda x: -x[1])
        tr.stage_end("embeddings")
        tr.mark("dataset_rank", top=scored[0][0] if scored else None, n=len(scored))
        return scored

    def resolve_dataset(
        self, question: str, *, session_dataset: str | None = None, margin: float | None = None
    ) -> str | None:
        if session_dataset:
            return session_dataset
        named = self.named_dataset_in_question(question)
        if named:
            return named
        margin = self.settings.dataset_margin if margin is None else margin
        terms = self.ambiguous_terms(question)
        cand_set: set[str] | None = None
        if terms:
            cand_set = {
                str(c.get("dataset"))
                for c in self.glossary_candidates(terms[0])
                if c.get("dataset") and not self.is_internal(str(c["dataset"]))
            }
            if len(cand_set) == 1:
                return next(iter(cand_set))
        ranked = self.rank_datasets_for_question(question, candidates=cand_set)
        if not ranked:
            return None
        if len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= margin:
            return ranked[0][0]
        return None

    def doc_sources(self) -> list[dict[str, Any]]:
        """Document retrieval sources declared in datasets.yaml."""
        out = []
        for d in self.dataset_list():
            for source in d.get("doc_sources") or []:
                if isinstance(source, dict):
                    item = dict(source)
                    item["dataset"] = d["id"]
                    out.append(item)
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

    def embed_cached(self, text: str) -> list[float]:
        key = f"q::{(text or '').strip().lower()}"
        if key in self._embed_cache:
            return self._embed_cache[key]
        vecs = self.embed([text])
        if vecs and vecs[0]:
            self._embed_cache[key] = vecs[0]
            return vecs[0]
        return []

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            from integrations.embeddings import embed_many
            return embed_many(texts)
        except Exception as exc:  # noqa: BLE001
            import logging
            logging.getLogger("integrations.knowledge").warning("embed failed: %s: %s", type(exc).__name__, exc)
            return [[] for _ in texts]


def _lexical_overlap(q: str, blob: str) -> float:
    qt = set(re.findall(r"[a-z0-9_]{3,}", (q or "").lower()))
    bt = set(re.findall(r"[a-z0-9_]{3,}", (blob or "").lower()))
    if not qt or not bt:
        return 0.0
    return len(qt & bt) / max(1, len(qt))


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

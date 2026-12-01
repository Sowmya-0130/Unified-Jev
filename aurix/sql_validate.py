"""sqlglot validator: literals, no literal outputs, no constant preds, no CAST on ID compares."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from aurix.knowledge import Knowledge

_META_RE = re.compile(
    r"(?is)\b(COL_LENGTH|COL_NAME|COLUMNPROPERTY|OBJECT_ID|OBJECT_NAME|OBJECT_SCHEMA_NAME|"
    r"SCHEMA_ID|SCHEMA_NAME|DB_ID|DB_NAME|TYPE_ID|TYPE_NAME)\s*\(|\bsys\."
)
_ID_TOKEN_RE = re.compile(
    r"\b([A-Za-z]*\d{2,}[A-Za-z0-9_-]*|[A-Z][A-Z0-9_]{3,}|ORDER_[A-Z0-9_]+)\b"
)


def id_tokens_raw(question: str) -> list[str]:
    return [m.group(1) for m in _ID_TOKEN_RE.finditer(question or "")]
_ISO_DATE_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?$"
)


@dataclass
class ValidateResult:
    ok: bool
    message: str = ""
    error_class: str = ""


def _schema_mapping(kb: Knowledge, dataset_id: str) -> dict:
    mapping: dict = {}
    for t in kb.tables_for_dataset(dataset_id):
        sch = str(t["schema"])
        name = str(t["name"])
        cols = kb.columns_for_table(sch, name)
        mapping.setdefault(sch, {})
        mapping[sch][name] = {c: "UNKNOWN" for c in cols}
        mapping[sch][name.lower()] = {c: "UNKNOWN" for c in cols}
        mapping.setdefault(sch.lower(), {})
        mapping[sch.lower()][name] = {c: "UNKNOWN" for c in cols}
        mapping[sch.lower()][name.lower()] = {c: "UNKNOWN" for c in cols}
    return mapping


def is_date_or_datetime_literal(raw: str) -> bool:
    s = (raw or "").strip()
    if not s:
        return False
    if _ISO_DATE_RE.match(s):
        return True
    for fmt in (
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%m/%d/%Y",
        "%d-%b-%Y",
        "%b %d %Y",
    ):
        try:
            datetime.strptime(s[:26], fmt)
            return True
        except ValueError:
            continue
    return False


def is_numeric_literal_str(raw: str) -> bool:
    s = (raw or "").strip().replace(",", "")
    if not s:
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def _allowed_string_literals(
    question: str,
    value_hits: list[dict[str, Any]] | None,
) -> set[str]:
    allowed: set[str] = set()
    for h in value_hits or []:
        for key in ("stored", "literal", "value"):
            v = h.get(key)
            if v is not None and str(v).strip():
                allowed.add(str(v).strip().lower())
    for m in _ID_TOKEN_RE.finditer(question or ""):
        allowed.add(m.group(1).lower())
    for m in re.finditer(r"'([^']+)'|\"([^\"]+)\"", question or ""):
        g = m.group(1) or m.group(2)
        if g:
            allowed.add(g.lower())
    return allowed


def _is_constant_predicate(node) -> bool:
    from sqlglot import exp

    if not isinstance(node, exp.EQ):
        return False
    left, right = node.left, node.right
    if isinstance(left, exp.Literal) and isinstance(right, exp.Literal):
        try:
            return left.this == right.this or (left.is_number and right.is_number)
        except Exception:  # noqa: BLE001
            return True
    return False


def _id_tokens(question: str) -> set[str]:
    return {m.group(1).lower() for m in _ID_TOKEN_RE.finditer(question or "")}


def _cast_on_id_compare(tree, question: str) -> str | None:
    """Reject CAST/CONVERT/TRY_CAST wrapping a column compared to an ID token."""
    from sqlglot import exp

    id_toks = _id_tokens(question)
    if not id_toks:
        return None

    def _lit_is_id(node) -> bool:
        if isinstance(node, exp.Literal) and node.is_string:
            return str(node.this or "").lower() in id_toks
        return False

    def _unwrap_cast(node):
        while isinstance(node, (exp.Cast, exp.TryCast)):
            node = node.this
        # CONVERT often parsed as Anonymous or Cast
        return node

    for eq in tree.find_all(exp.EQ):
        left, right = eq.left, eq.right
        for a, b in ((left, right), (right, left)):
            if not _lit_is_id(b):
                continue
            # a is CAST(col AS ...) compared to ID
            if isinstance(a, (exp.Cast, exp.TryCast)):
                inner = _unwrap_cast(a)
                if isinstance(inner, exp.Column):
                    return f"CAST/CONVERT on ID column {inner.name} blocked — compare as string"
            # CONVERT(type, col) as Anonymous
            if isinstance(a, exp.Anonymous) and str(a.this or "").lower() in {
                "convert",
                "try_convert",
                "cast",
                "try_cast",
            }:
                return "CAST/CONVERT on ID column blocked — compare as string"
    # Also raw SQL regex for CONVERT( … ID_col …
    return None


def validate_sql(
    sql: str,
    kb: Knowledge,
    dataset_id: str,
    *,
    question: str = "",
    value_hits: list[dict[str, Any]] | None = None,
) -> ValidateResult:
    from aurix.readonly_sql import assert_readonly_sql, normalize_agent_sql_identifiers

    sql = normalize_agent_sql_identifiers(sql or "")
    try:
        assert_readonly_sql(sql)
    except ValueError as exc:
        return ValidateResult(False, str(exc), "readonly")

    if _META_RE.search(sql):
        return ValidateResult(False, "metadata functions / sys.* blocked", "metadata")

    try:
        import sqlglot
        from sqlglot import exp
        from sqlglot.optimizer.qualify import qualify

        trees = sqlglot.parse(sql, read="tsql")
        if len(trees) != 1 or trees[0] is None:
            return ValidateResult(False, "Multiple SQL statements are not allowed", "readonly")
        tree = trees[0]
        for bad, label in (
            (exp.Insert, "INSERT"),
            (exp.Update, "UPDATE"),
            (exp.Delete, "DELETE"),
            (exp.Create, "DDL"),
            (exp.Drop, "DDL"),
            (exp.Command, "admin"),
            (exp.Execute, "EXEC"),
        ):
            if list(tree.find_all(bad)):
                return ValidateResult(False, f"{label} blocked — read-only", "readonly")
        if list(tree.find_all(exp.Into)):
            return ValidateResult(False, "SELECT INTO blocked — read-only", "readonly")
        if list(tree.find_all(exp.Values)) and not list(tree.find_all(exp.Table)):
            return ValidateResult(False, "VALUES-only / constant SELECT blocked", "no_table")

        cast_msg = _cast_on_id_compare(tree, question)
        if cast_msg:
            return ValidateResult(False, cast_msg, "id_cast")
        # Raw T-SQL CONVERT pattern near ID tokens
        for tok in _id_tokens(question):
            if re.search(
                rf"(?is)(try_)?convert\s*\([^)]*.{{0,80}}|\b(try_)?cast\s*\([^)]*.{{0,80}}",
                sql,
            ) and re.search(rf"(?i)'{re.escape(tok)}'", sql):
                # only flag if cast appears in same predicate roughly
                if re.search(
                    rf"(?is)((try_)?cast|(try_)?convert)\s*\([^)]+\)\s*=\s*'{re.escape(tok)}'"
                    rf"|'{re.escape(tok)}'\s*=\s*((try_)?cast|(try_)?convert)\s*\(",
                    sql,
                ):
                    return ValidateResult(
                        False, "CAST/CONVERT on ID compare blocked — compare as string", "id_cast"
                    )

        cte_names = {
            (c.alias_or_name or "").lower()
            for c in tree.find_all(exp.CTE)
            if c.alias_or_name
        }
        select_aliases: set[str] = set()
        for sel in tree.find_all(exp.Select):
            for proj in sel.expressions:
                al = getattr(proj, "alias_or_name", None) or getattr(proj, "alias", None)
                if al:
                    select_aliases.add(str(al).lower())
                if isinstance(proj, exp.Alias) and proj.alias:
                    select_aliases.add(str(proj.alias).lower())

        tables: list[str] = []
        alias_to_table: dict[str, str] = {}
        for t in tree.find_all(exp.Table):
            name = (t.name or "").lower()
            db = (t.db or "").lower()
            if name in cte_names:
                continue
            key = f"{db}.{name}" if db else name
            tables.append(key)
            alias = (t.alias_or_name or name or "").lower()
            if alias:
                alias_to_table[alias] = key

        if not tables:
            return ValidateResult(False, "SQL has no real table", "no_table")

        allowed = kb.allowed_table_keys(dataset_id)
        resolved_tables: list[str] = []
        if allowed and tables:
            bad = []
            for t in tables:
                if "." not in t:
                    matches = [a for a in allowed if a.endswith("." + t)]
                    if matches:
                        resolved_tables.append(matches[0])
                        continue
                    bad.append(t)
                    continue
                if t not in allowed:
                    bad.append(t)
                else:
                    resolved_tables.append(t)
            if bad:
                return ValidateResult(
                    False,
                    f"tables not in dataset {dataset_id}: {', '.join(bad[:6])}",
                    "dataset_scope",
                )

        for sel in tree.find_all(exp.Select):
            parent_cte = sel.find_ancestor(exp.CTE)
            for proj in sel.expressions:
                node = proj.this if isinstance(proj, exp.Alias) else proj
                if isinstance(node, exp.Literal) and node.is_string:
                    if parent_cte is None:
                        return ValidateResult(
                            False, "string-literal output column blocked", "literal_output"
                        )

        for where in tree.find_all(exp.Where):
            for node in where.walk():
                if _is_constant_predicate(node):
                    return ValidateResult(False, "constant predicate blocked", "constant_pred")
        for having in tree.find_all(exp.Having):
            for node in having.walk():
                if _is_constant_predicate(node):
                    return ValidateResult(False, "constant predicate blocked", "constant_pred")

        allowed_lits = _allowed_string_literals(question, value_hits)
        stored = kb.stored_values_for_dataset(dataset_id)
        if question or value_hits is not None:
            bad_lits: list[str] = []
            for clause in list(tree.find_all(exp.Where)) + list(tree.find_all(exp.Having)):
                for lit in clause.find_all(exp.Literal):
                    if not lit.is_string:
                        continue
                    raw = str(lit.this or "")
                    core = raw.strip("%_").strip()
                    if not core:
                        continue
                    # Date/datetime and numeric string literals always allowed
                    if is_date_or_datetime_literal(core) or is_numeric_literal_str(core):
                        continue
                    low = core.lower()
                    if low in allowed_lits or raw.lower() in allowed_lits:
                        continue
                    if low in stored and low in (question or "").lower():
                        continue
                    if any(a and (a in low or low in a) for a in allowed_lits):
                        continue
                    bad_lits.append(raw)
            if bad_lits:
                return ValidateResult(
                    False,
                    f"unverified string literals in WHERE/HAVING: {', '.join(bad_lits[:4])}",
                    "literal_filter",
                )

        schema = _schema_mapping(kb, dataset_id)
        try:
            qualified = qualify(
                tree,
                schema=schema,
                dialect="tsql",
                identify=True,
                validate_qualify_columns=False,
            )
        except Exception:
            qualified = tree

        col_bad: list[str] = []
        for col in qualified.find_all(exp.Column):
            cname = (col.name or "").strip()
            if not cname or cname == "*":
                continue
            clow = cname.lower()
            if clow in select_aliases or clow in cte_names:
                continue
            table_ref = (col.table or "").lower()
            candidates: list[str] = []
            if table_ref:
                key = alias_to_table.get(table_ref, table_ref)
                if "." not in key:
                    matches = [a for a in allowed if a.endswith("." + key)]
                    key = matches[0] if matches else key
                candidates = [key]
            else:
                candidates = resolved_tables or list(allowed)
            found = False
            for tk in candidates:
                if "." not in tk:
                    continue
                sch, tname = tk.split(".", 1)
                cols = {c.lower() for c in kb.columns_for_table(sch, tname)}
                if not cols:
                    found = True
                    break
                if clow in cols:
                    found = True
                    break
            if not found and table_ref in cte_names:
                found = True
            if not found and candidates:
                soft = any(
                    not kb.columns_for_table(*tk.split(".", 1))
                    for tk in candidates
                    if "." in tk
                )
                if not soft:
                    col_bad.append(cname)
        if col_bad:
            return ValidateResult(
                False,
                f"unknown columns: {', '.join(sorted(set(col_bad))[:8])}",
                "column",
            )

        uniq = sorted(set(resolved_tables))
        if len(uniq) > 1:
            allowed_joins = kb.allowed_joins(dataset_id)
            for i, a in enumerate(uniq):
                for b in uniq[i + 1 :]:
                    if frozenset({a, b}) not in allowed_joins:
                        return ValidateResult(
                            False,
                            f"join not allowed: {a} ↔ {b}",
                            "join",
                        )

    except Exception as exc:  # noqa: BLE001
        return ValidateResult(False, f"parse error: {exc}", "parse")

    return ValidateResult(True, "ok")

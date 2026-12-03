"""sqlglot validator: literals, no literal outputs, no constant preds, no CAST on ID compares."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from integrations.knowledge import Knowledge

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
    # value_absent: values the user named that the database really does not hold, and the user-named
    # values in the same SQL that it does hold. Used to answer "not in the database" instead of an error.
    absent: list = field(default_factory=list)
    kept: list = field(default_factory=list)

_NUM_TYPES = ("int", "bigint", "smallint", "tinyint", "decimal", "numeric", "float", "real", "money", "bit")
_TEXT_TYPES = ("char", "varchar", "nvarchar", "nchar", "text", "ntext")
_LIVE_LITERAL_CACHE: dict[tuple[str, str, str], bool] = {}


def _type_family(sql_type: str) -> str:
    t = (sql_type or "").lower()
    if not t:
        return ""
    if any(t.startswith(n) for n in _NUM_TYPES):
        return "number"
    if any(x in t for x in _TEXT_TYPES):
        return "text"
    return "other"


def _resolve_table(alias_or_name: str, alias_to_table: dict[str, str], allowed: set[str]) -> str:
    key = alias_to_table.get((alias_or_name or "").lower(), (alias_or_name or "").lower())
    if key and "." not in key:
        matches = [a for a in allowed if a.endswith("." + key)]
        key = matches[0] if matches else key
    return key


def _check_join_conditions(tree, kb: Knowledge, dataset_id: str, alias_to_table: dict[str, str]) -> ValidateResult | None:
    """Every JOIN ON a.x = b.y between two dataset tables must be an allowed key pair of equal type."""
    from sqlglot import exp

    allowed = set(kb.allowed_table_keys(dataset_id))
    keys = [k for k in kb.allowed_join_keys(dataset_id) if k.get("ok")]
    key_set = {
        frozenset({(k["left"], str(k["left_col"]).lower()), (k["right"], str(k["right_col"]).lower())})
        for k in keys
    }
    for join in tree.find_all(exp.Join):
        on = join.args.get("on")
        if on is None:
            continue
        for eq in on.find_all(exp.EQ):
            left, right = eq.left, eq.right
            if not (isinstance(left, exp.Column) and isinstance(right, exp.Column)):
                continue
            if not left.table or not right.table:
                continue
            lt = _resolve_table(left.table, alias_to_table, allowed)
            rt = _resolve_table(right.table, alias_to_table, allowed)
            if lt == rt or lt not in allowed or rt not in allowed:
                continue
            lf = _type_family(kb.column_type(lt, left.name))
            rf = _type_family(kb.column_type(rt, right.name))
            if lf and rf and lf != rf and "other" not in (lf, rf):
                return ValidateResult(
                    False,
                    f"join on columns of different types: {lt}.{left.name} ({lf}) = {rt}.{right.name} ({rf}); "
                    "use a single table if one already answers the question",
                    "join",
                )
            if frozenset({(lt, left.name.lower()), (rt, right.name.lower())}) not in key_set:
                hint = "; ".join(
                    f"{k['left']}.{k['left_col']} = {k['right']}.{k['right_col']}"
                    for k in keys
                    if {k["left"], k["right"]} == {lt, rt}
                )
                return ValidateResult(
                    False,
                    f"join condition not allowed: {lt}.{left.name} = {rt}.{right.name}"
                    + (f"; allowed: {hint}" if hint else "; no join key between these tables"),
                    "join",
                )
    return None


_LABEL_NOISE = {"name", "names", "code", "desc", "description", "title", "label", "text", "value"}
_ID_LIKE = re.compile(r"(?i)(^|_)(id|key|code|no|num|number)$|id$")


def _concept(name: str) -> set[str]:
    """Words naming what a column is about, without generic label words (department_name -> {department})."""
    parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", name or "").replace("_", " ").lower().split()
    return {w for w in parts if len(w) >= 3 and w not in _LABEL_NOISE}


def _check_join_necessity(tree, kb: Knowledge, dataset_id: str, alias_to_table: dict[str, str]) -> ValidateResult | None:
    """Reject a JOIN whose only contribution is a text label the base table already has.

    Example: COUNT(*) ... FROM employees JOIN department_info ... GROUP BY department_info.Department_Name
    while employees.department already holds the department: the join can drop or duplicate rows and
    changes the answer. Generic: compares column-name concepts and types from the profiled catalog."""
    from sqlglot import exp

    allowed = set(kb.allowed_table_keys(dataset_id))
    frm = tree.find(exp.From)
    base = frm.find(exp.Table) if frm is not None else None
    if base is None:
        return None
    base_key = _resolve_table(base.alias_or_name, alias_to_table, allowed)
    if base_key not in allowed:
        return None
    b_schema, b_name = base_key.split(".", 1)
    base_labels = [
        c for c in kb.columns_for_table(b_schema, b_name)
        if _type_family(kb.column_type(base_key, c)) == "text" and not _ID_LIKE.search(c) and _concept(c)
    ]
    if not base_labels:
        return None
    for join in tree.find_all(exp.Join):
        jt = join.find(exp.Table)
        if jt is None:
            continue
        j_key = _resolve_table(jt.alias_or_name, alias_to_table, allowed)
        if j_key == base_key or j_key not in allowed:
            continue
        on = join.args.get("on")
        on_ids = {id(c) for c in on.find_all(exp.Column)} if on is not None else set()
        used = [
            c for c in tree.find_all(exp.Column)
            if id(c) not in on_ids and c.table and _resolve_table(c.table, alias_to_table, allowed) == j_key
        ]
        if not used:
            continue
        pairs = []
        for col in used:
            if _type_family(kb.column_type(j_key, col.name)) != "text":
                break  # the joined table contributes a measure or key: the join is needed
            concept = _concept(col.name)
            twin = next((b for b in base_labels if concept and (concept <= _concept(b) or _concept(b) <= concept)), None)
            if twin is None:
                break
            pairs.append((col.name, twin))
        else:
            jcol, bcol = pairs[0]
            return ValidateResult(
                False,
                f"unnecessary join: {base_key}.{bcol} already holds {j_key}.{jcol}; "
                f"use {base_key}.{bcol} on the single table {base_key} without any JOIN",
                "join",
            )
    return None


def _check_blended_measures(tree, kb: Knowledge | None = None, dataset_id: str = "",
                            tables_in_sql: list[str] | None = None) -> ValidateResult | None:
    """Reject SUM/AVG/MIN/MAX over COALESCE of different columns: it silently mixes two measures
    (e.g. delivered quantity falling back to ordered quantity, or two tables glued together) and
    changes the totals. The repair message names ONE table: the first fact table of the dataset (in
    the catalog's own order) among the tables the SQL used."""
    from sqlglot import exp

    for agg in tree.find_all(exp.Sum, exp.Avg, exp.Min, exp.Max):
        for co in agg.find_all(exp.Coalesce):
            names = {c.name.lower() for c in co.find_all(exp.Column)}
            if len(names) >= 2:
                hint = ""
                if kb is not None and dataset_id and tables_in_sql:
                    used = set(tables_in_sql)
                    ordered = [f"{t['schema']}.{t['name']}".lower() for t in kb.tables_for_dataset(dataset_id)]
                    roles = {f"{t['schema']}.{t['name']}".lower(): str(t.get("role") or "") for t in kb.tables_for_dataset(dataset_id)}
                    cands = [t for t in ordered if t in used]
                    main = next((t for t in cands if roles.get(t) == "fact"), cands[0] if cands else "")
                    if main:
                        hint = f"; use only the table {main}"
                return ValidateResult(
                    False,
                    f"do not blend different columns ({', '.join(sorted(names))}) inside an aggregate with COALESCE "
                    f"and do not combine tables{hint}; aggregate the single column that answers the question",
                    "measure",
                )
    return None


def _column_words(name: str) -> set[str]:
    parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", name or "").replace("_", " ").lower().split()
    return {w for w in parts if len(w) >= 4}


def _literal_column(lit, alias_to_table: dict[str, str], allowed: set[str]) -> tuple[str, str] | None:
    """(table_key, column) the string literal is compared to with = or IN, else None."""
    from sqlglot import exp

    parent = lit.parent
    col = None
    if isinstance(parent, exp.EQ):
        other = parent.right if parent.left is lit else parent.left
        col = other if isinstance(other, exp.Column) else None
    elif isinstance(parent, exp.In):
        col = parent.this if isinstance(parent.this, exp.Column) else None
    if col is None:
        return None
    if col.table:
        table = _resolve_table(col.table, alias_to_table, allowed)
    else:
        tables = {v for v in alias_to_table.values()}
        resolved = {_resolve_table(t, {}, allowed) for t in tables}
        resolved = {t for t in resolved if t in allowed}
        table = next(iter(resolved)) if len(resolved) == 1 else ""
    if table not in allowed:
        return None
    return table, col.name


def _literal_exists_live(table_key: str, column: str, value: str) -> bool:
    """Read-only existence check for a filter value (cached). Any failure -> not verified."""
    cache_key = (table_key, column.lower(), value)
    if cache_key in _LIVE_LITERAL_CACHE:
        return _LIVE_LITERAL_CACHE[cache_key]
    ok = False
    try:
        from integrations.sql_pool import execute_readonly

        sch, name = table_key.split(".", 1)
        safe = value.replace("'", "''")
        sql = f"SELECT TOP 1 1 AS ok FROM [{sch}].[{name}] WHERE [{column}] = N'{safe}'"
        ok = bool(execute_readonly(sql, timeout_s=3.0))
    except Exception:  # noqa: BLE001
        ok = False
    _LIVE_LITERAL_CACHE[cache_key] = ok
    return ok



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


def _value_presence(table_key: str, column: str, value: str) -> bool | None:
    """True/False from a read-only lookup; None when the lookup itself failed (unknown, never 'absent')."""
    try:
        from integrations.sql_pool import execute_readonly

        sch, name = table_key.split(".", 1)
        safe = value.replace("'", "''")
        rows = execute_readonly(f"SELECT TOP 1 1 AS ok FROM [{sch}].[{name}] WHERE [{column}] = N'{safe}'", timeout_s=3.0)
        return bool(rows)
    except Exception:  # noqa: BLE001
        return None


def _named_in_question(value: str, question: str) -> bool:
    """The user typed this value (whole words, case-insensitive)."""
    v = re.escape((value or "").strip().lower())
    return bool(v) and re.search(rf"(?<![a-z0-9]){v}(?![a-z0-9])", (question or "").lower()) is not None


def known_column_values(kb: Knowledge, table_key: str, column: str, limit: int = 15) -> list[str]:
    """Values of a column as profiled (for telling the user what the column does hold)."""
    sch, _, name = table_key.partition(".")
    prof = kb.profile_for(sch, name) or {}
    for c in prof.get("columns") or []:
        if str(c.get("name") or "").lower() == column.lower():
            vals = c.get("distinct_values") or [t.get("value") for t in c.get("top_values") or []]
            return [str(v) for v in vals if v is not None][:limit]
    return []


def _near_value(kb: Knowledge, table_key: str, column: str, value: str) -> str | None:
    """A stored value that is the same word in another form ('Laptop' for 'Laptops'), if any."""
    from core.normalize import singular

    want = singular(value.strip().lower())
    for v in known_column_values(kb, table_key, column, limit=500):
        if singular(v.strip().lower()) == want and v.strip().lower() != value.strip().lower():
            return v
    return None


def validate_sql(
    sql: str,
    kb: Knowledge,
    dataset_id: str,
    *,
    question: str = "",
    value_hits: list[dict[str, Any]] | None = None,
) -> ValidateResult:
    from integrations.readonly_sql import assert_readonly_sql, normalize_agent_sql_identifiers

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
                r"(?is)(try_)?convert\s*\([^)]*.{0,80}|\b(try_)?cast\s*\([^)]*.{0,80}",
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

        params = sorted({n.sql() for n in tree.find_all(exp.Parameter, exp.Placeholder)})
        if params:
            return ValidateResult(False, f"query needs a value the question did not give: {', '.join(params[:3])}",
                                  "needs_value")

        allowed_lits = _allowed_string_literals(question, value_hits)
        stored = kb.stored_values_for_dataset(dataset_id)
        absent: list[dict[str, str]] = []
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
                    target = _literal_column(lit, alias_to_table, set(allowed or []))
                    if target is not None:
                        q_words = set(re.findall(r"[a-z0-9]{4,}", (question or "").lower()))
                        if _column_words(target[1]) & q_words and _literal_exists_live(
                            target[0], target[1], core
                        ):
                            continue  # value really stored in a column the question asks about
                        if _named_in_question(core, question) and core.lower() not in stored:
                            near = _near_value(kb, target[0], target[1], core)
                            if near:
                                bad_lits.append(f"{raw} (stored value is '{near}')")
                                continue
                            if _value_presence(target[0], target[1], core) is False:
                                absent.append({"value": core, "table": target[0], "column": target[1]})
                                continue
                    bad_lits.append(raw)
            if bad_lits:
                return ValidateResult(
                    False,
                    f"unverified string literals in WHERE/HAVING: {', '.join(bad_lits[:4])}",
                    "literal_filter",
                )
            if absent:
                gone = {a["value"].lower() for a in absent}
                kept = sorted({
                    str(lit.this).strip("%_").strip()
                    for clause in list(tree.find_all(exp.Where)) + list(tree.find_all(exp.Having))
                    for lit in clause.find_all(exp.Literal)
                    if lit.is_string and str(lit.this).strip("%_").strip().lower() not in gone
                    and _named_in_question(str(lit.this).strip("%_").strip(), question)
                })
                return ValidateResult(
                    False,
                    "values not in the database: " + ", ".join(
                        f"'{a['value']}' ({a['table']}.{a['column']})" for a in absent),
                    "value_absent", absent=absent, kept=kept,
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

        blended = _check_blended_measures(tree, kb, dataset_id, resolved_tables)
        if blended is not None:
            return blended

        uniq = sorted(set(resolved_tables))
        if len(uniq) > 1:
            allowed_joins = kb.allowed_joins(dataset_id)
            # The tables must be connected through allowed joins (orders - order_items - products is
            # fine even though orders and products are not joined directly).
            reached, frontier = {uniq[0]}, [uniq[0]]
            while frontier:
                cur = frontier.pop()
                for other in uniq:
                    if other not in reached and frozenset({cur, other}) in allowed_joins:
                        reached.add(other)
                        frontier.append(other)
            unlinked = [t for t in uniq if t not in reached]
            if unlinked:
                return ValidateResult(
                    False,
                    f"join not allowed: {uniq[0]} ↔ {unlinked[0]} (no allowed join path)",
                    "join",
                )
            join_issue = _check_join_conditions(tree, kb, dataset_id, alias_to_table)
            if join_issue is None:
                join_issue = _check_join_necessity(tree, kb, dataset_id, alias_to_table)
            if join_issue is not None:
                return join_issue

    except Exception as exc:  # noqa: BLE001
        return ValidateResult(False, f"parse error: {exc}", "parse")

    return ValidateResult(True, "ok")
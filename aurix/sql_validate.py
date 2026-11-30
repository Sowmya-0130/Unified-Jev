"""sqlglot SELECT-only validator scoped to a dataset's tables."""
from __future__ import annotations

import re
from dataclasses import dataclass

from aurix.knowledge import Knowledge


@dataclass
class ValidateResult:
    ok: bool
    message: str = ""
    error_class: str = ""


def validate_sql(sql: str, kb: Knowledge, dataset_id: str) -> ValidateResult:
    from sql_safety import assert_readonly_sql, normalize_agent_sql_identifiers

    sql = normalize_agent_sql_identifiers(sql or "")
    try:
        assert_readonly_sql(sql)
    except ValueError as exc:
        return ValidateResult(False, str(exc), "readonly")

    try:
        import sqlglot
        from sqlglot import exp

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
        # CTE names (allowed aliases)
        cte_names = {
            (c.alias_or_name or "").lower()
            for c in tree.find_all(exp.CTE)
            if c.alias_or_name
        }
        tables = []
        for t in tree.find_all(exp.Table):
            name = (t.name or "").lower()
            catalog = (t.catalog or "").lower()
            db = (t.db or "").lower()
            if name in cte_names:
                continue
            if db:
                tables.append(f"{db}.{name}")
            elif catalog and db:
                tables.append(f"{db}.{name}")
            else:
                # bare name — may be CTE alias already skipped
                if name and name not in cte_names:
                    tables.append(name)
    except Exception as exc:  # noqa: BLE001
        return ValidateResult(False, f"parse error: {exc}", "parse")

    allowed = kb.allowed_table_keys(dataset_id)
    if allowed and tables:
        bad = []
        for t in tables:
            if "." not in t:
                # unqualified — accept if any allowed table shares the name
                if any(a.endswith("." + t) for a in allowed):
                    continue
                bad.append(t)
                continue
            if t not in allowed:
                bad.append(t)
        if bad:
            return ValidateResult(
                False,
                f"tables not in dataset {dataset_id}: {', '.join(bad[:6])}",
                "dataset_scope",
            )
    return ValidateResult(True, "ok")

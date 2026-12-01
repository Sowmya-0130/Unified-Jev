#!/usr/bin/env python3
"""
Read-only live profiler → knowledge/db_profile.json + docs/DATA_GUIDE.md.

Config (env, all optional):
  PROFILE_SAMPLE_ROWS=200
  PROFILE_DEEP_TOP_N=40
  PROFILE_QUERY_TIMEOUT_S= (defaults to SQL_QUERY_TIMEOUT_S)
  PROFILE_INFER_JOIN_SAMPLE=80
  PROFILE_LOW_CARD_MAX=40
  PROFILE_OUT_JSON=knowledge/db_profile.json
  PROFILE_OUT_MD=docs/DATA_GUIDE.md

Never writes to the database. Masks emails/phones/names in samples.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# ODBC before pandas (I-10)
import aurix.db as metadata  # noqa: F401
from aurix.db import fetch_dataframe_readonly, warm_odbc_connection

from aurix.config import (
    AZURE_SEARCH_SERVICE_ENDPOINT,
    AZURE_SQL_DATABASE,
    AZURE_SQL_USERNAME,
    IN_Name,
    SQL_QUERY_TIMEOUT_S,
    _env,
    _env_float,
    _env_int,
    azure_search_credential,
)

SAMPLE_ROWS = max(20, _env_int("PROFILE_SAMPLE_ROWS", 200))
DEEP_TOP_N = max(5, _env_int("PROFILE_DEEP_TOP_N", 40))
QUERY_TIMEOUT = max(
    5.0,
    float(_env("PROFILE_QUERY_TIMEOUT_S") or SQL_QUERY_TIMEOUT_S or 25),
)
JOIN_SAMPLE = max(20, _env_int("PROFILE_INFER_JOIN_SAMPLE", 80))
LOW_CARD_MAX = max(5, _env_int("PROFILE_LOW_CARD_MAX", 40))
OUT_JSON = ROOT / (_env("PROFILE_OUT_JSON") or "knowledge/db_profile.json")
OUT_MD = ROOT / (_env("PROFILE_OUT_MD") or "docs/DATA_GUIDE.md")

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"(?:\+?\d[\d\-.()\s]{7,}\d)")
_NAMEISH = re.compile(r"\b(name|email|phone|mobile|ssn|address)\b", re.I)


def _q(sql: str, *, timeout_s: float | None = None):
    return fetch_dataframe_readonly(sql, timeout_s=timeout_s or QUERY_TIMEOUT)


def _bracket(schema: str, table: str) -> str:
    return f"[{schema.replace(']', ']]')}].[{table.replace(']', ']]')}]"


def _col(name: str) -> str:
    return f"[{name.replace(']', ']]')}]"


def mask_val(v: Any, *, col: str = "") -> str:
    if v is None:
        return "NULL"
    s = str(v)
    if len(s) > 80:
        s = s[:77] + "…"
    if _EMAIL.search(s):
        return _EMAIL.sub("****", s)
    if _PHONE.search(s) and sum(c.isdigit() for c in s) >= 7:
        return "****"
    if _NAMEISH.search(col) and s not in ("NULL", "") and not s.replace(".", "", 1).isdigit():
        if len(s) > 2:
            return s[:1] + "****"
    return s


def _safe(fn, default=None):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        return default if default is not None else {"error": f"{type(exc).__name__}: {exc}"}


# ── Step 1: access ───────────────────────────────────────────────────────────


def step_access() -> dict[str, Any]:
    out: dict[str, Any] = {"blocks": []}
    warm_odbc_connection()
    basic = _q(
        """
        SELECT
          DB_NAME() AS database_name,
          SUSER_SNAME() AS login_name,
          ORIGINAL_LOGIN() AS original_login,
          USER_NAME() AS user_name,
          CONVERT(nvarchar(200), SERVERPROPERTY('ProductVersion')) AS product_version,
          CONVERT(nvarchar(100), SERVERPROPERTY('Edition')) AS edition,
          CONVERT(nvarchar(100), DATABASEPROPERTYEX(DB_NAME(), 'Collation')) AS collation,
          LEFT(@@VERSION, 200) AS version_banner
        """
    )
    row = basic.iloc[0].to_dict()
    out.update({k: (None if v != v else v) for k, v in row.items()})  # NaN→None

    size = _safe(
        lambda: _q(
            """
            SELECT
              SUM(CAST(FILEPROPERTY(name, 'SpaceUsed') AS bigint) * 8.0 / 1024) AS used_mb,
              SUM(CAST(size AS bigint) * 8.0 / 1024) AS allocated_mb
            FROM sys.database_files
            """
        ).iloc[0].to_dict()
    )
    out["size"] = size

    roles = _safe(
        lambda: _q(
            """
            SELECT dp.name AS role_name
            FROM sys.database_role_members drm
            JOIN sys.database_principals dp ON drm.role_principal_id = dp.principal_id
            JOIN sys.database_principals mp ON drm.member_principal_id = mp.principal_id
            WHERE mp.name = USER_NAME()
            ORDER BY dp.name
            """
        )["role_name"].tolist()
    )
    out["database_roles"] = roles if isinstance(roles, list) else []
    if isinstance(roles, dict) and roles.get("error"):
        out["blocks"].append(f"role listing: {roles['error']}")
        out["database_roles"] = []

    # Permission probes (read-only)
    probes = {
        "sys_tables": "SELECT TOP 1 1 AS ok FROM sys.tables",
        "dm_db_partition_stats": (
            "SELECT TOP 1 row_count FROM sys.dm_db_partition_stats "
            "WHERE index_id IN (0,1)"
        ),
        "sys_foreign_keys": "SELECT TOP 1 1 AS ok FROM sys.foreign_keys",
        "information_schema": (
            "SELECT TOP 1 TABLE_NAME FROM INFORMATION_SCHEMA.TABLES"
        ),
    }
    out["permission_probes"] = {}
    for name, sql in probes.items():
        try:
            _q(sql, timeout_s=min(15.0, QUERY_TIMEOUT))
            out["permission_probes"][name] = "ok"
        except Exception as exc:  # noqa: BLE001
            out["permission_probes"][name] = f"FAIL: {type(exc).__name__}: {exc}"
            out["blocks"].append(f"{name}: {exc}")

    # Is login only in db_datareader?
    role_set = {str(r).lower() for r in out["database_roles"]}
    out["appears_read_only_role"] = bool(role_set) and role_set <= {
        "db_datareader",
        "db_denydatawriter",
        "public",
    }
    out["guess_note"] = (
        "Role membership from sys.database_role_members; "
        "server-level roles not fully enumerated (guess — verify)."
    )
    return out


# ── Step 2: structure ────────────────────────────────────────────────────────


def step_structure() -> dict[str, Any]:
    cols = _q(
        """
        SELECT
          s.name AS schema_name,
          o.name AS object_name,
          o.type_desc AS object_type,
          c.name AS column_name,
          c.column_id,
          ty.name AS type_name,
          c.max_length,
          c.precision,
          c.scale,
          c.is_nullable,
          c.is_identity
        FROM sys.objects o
        JOIN sys.schemas s ON o.schema_id = s.schema_id
        JOIN sys.columns c ON c.object_id = o.object_id
        JOIN sys.types ty ON c.user_type_id = ty.user_type_id
        WHERE o.type IN ('U', 'V') AND o.is_ms_shipped = 0
        ORDER BY s.name, o.name, c.column_id
        """
    )

    pk = _safe(
        lambda: _q(
            """
            SELECT
              OBJECT_SCHEMA_NAME(ic.object_id) AS schema_name,
              OBJECT_NAME(ic.object_id) AS object_name,
              COL_NAME(ic.object_id, ic.column_id) AS column_name,
              i.is_primary_key,
              i.is_unique
            FROM sys.index_columns ic
            JOIN sys.indexes i
              ON ic.object_id = i.object_id AND ic.index_id = i.index_id
            WHERE i.is_primary_key = 1 OR i.is_unique = 1
            """
        )
    )

    fks = _safe(
        lambda: _q(
            """
            SELECT
              OBJECT_SCHEMA_NAME(fk.parent_object_id) AS parent_schema,
              OBJECT_NAME(fk.parent_object_id) AS parent_table,
              COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS parent_column,
              OBJECT_SCHEMA_NAME(fk.referenced_object_id) AS ref_schema,
              OBJECT_NAME(fk.referenced_object_id) AS ref_table,
              COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS ref_column,
              fk.name AS fk_name
            FROM sys.foreign_keys fk
            JOIN sys.foreign_key_columns fkc
              ON fk.object_id = fkc.constraint_object_id
            """
        )
    )

    # Row counts
    row_counts: dict[tuple[str, str], int | None] = {}
    can_partition = True
    try:
        rc = _q(
            """
            SELECT
              OBJECT_SCHEMA_NAME(p.object_id) AS schema_name,
              OBJECT_NAME(p.object_id) AS object_name,
              SUM(p.row_count) AS row_count
            FROM sys.dm_db_partition_stats p
            JOIN sys.objects o ON p.object_id = o.object_id
            WHERE p.index_id IN (0, 1) AND o.type = 'U' AND o.is_ms_shipped = 0
            GROUP BY p.object_id
            """
        )
        for r in rc.itertuples(index=False):
            row_counts[(str(r.schema_name), str(r.object_name))] = int(r.row_count or 0)
    except Exception:  # noqa: BLE001
        can_partition = False

    objects: dict[tuple[str, str], dict[str, Any]] = {}
    for r in cols.itertuples(index=False):
        key = (str(r.schema_name), str(r.object_name))
        if key not in objects:
            objects[key] = {
                "schema": r.schema_name,
                "name": r.object_name,
                "type": str(r.object_type),
                "columns": [],
                "row_count": row_counts.get(key),
                "pk_columns": [],
                "unique_columns": [],
            }
        objects[key]["columns"].append(
            {
                "name": r.column_name,
                "type_name": r.type_name,
                "max_length": int(r.max_length) if r.max_length == r.max_length else None,
                "precision": int(r.precision) if r.precision == r.precision else None,
                "scale": int(r.scale) if r.scale == r.scale else None,
                "nullable": bool(r.is_nullable),
                "identity": bool(r.is_identity),
            }
        )

    if hasattr(pk, "itertuples"):
        for r in pk.itertuples(index=False):
            key = (str(r.schema_name), str(r.object_name))
            if key not in objects:
                continue
            if bool(r.is_primary_key):
                objects[key]["pk_columns"].append(str(r.column_name))
            elif bool(r.is_unique):
                objects[key]["unique_columns"].append(str(r.column_name))

    fk_list = []
    if hasattr(fks, "itertuples"):
        for r in fks.itertuples(index=False):
            fk_list.append(
                {
                    "parent": f"{r.parent_schema}.{r.parent_table}",
                    "parent_column": r.parent_column,
                    "ref": f"{r.ref_schema}.{r.ref_table}",
                    "ref_column": r.ref_column,
                    "name": r.fk_name,
                    "kind": "declared",
                }
            )

    # Views without partition stats: leave row_count None or 0 attempt skipped
    # Clone detection by column signature
    sig_map: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key, obj in objects.items():
        if "TABLE" not in str(obj["type"]).upper() and obj["type"] != "USER_TABLE":
            # type_desc is USER_TABLE / VIEW
            pass
        cols_sig = tuple(sorted(c["name"].lower() for c in obj["columns"]))
        sig = "|".join(cols_sig)
        if obj["type"] == "USER_TABLE":
            sig_map[sig].append(key)

    clones = []
    for sig, keys in sig_map.items():
        if len(keys) < 2:
            continue
        ranked = sorted(
            keys,
            key=lambda k: (objects[k]["row_count"] is not None, objects[k]["row_count"] or 0),
            reverse=True,
        )
        main = ranked[0]
        clones.append(
            {
                "column_signature": sig[:200] + ("…" if len(sig) > 200 else ""),
                "tables": [
                    {
                        "table": f"{s}.{t}",
                        "row_count": objects[(s, t)]["row_count"],
                    }
                    for s, t in ranked
                ],
                "likely_main": f"{main[0]}.{main[1]}",
                "note": "(guess — verify) highest row_count treated as main",
            }
        )

    empty = [
        f"{o['schema']}.{o['name']}"
        for o in objects.values()
        if o["type"] == "USER_TABLE" and o["row_count"] == 0
    ]

    by_schema: dict[str, int] = defaultdict(int)
    for o in objects.values():
        by_schema[o["schema"]] += 1

    return {
        "can_read_partition_stats": can_partition,
        "objects": list(objects.values()),
        "foreign_keys": fk_list,
        "clones": clones,
        "empty_tables": empty,
        "table_count_by_schema": dict(by_schema),
        "user_table_count": sum(1 for o in objects.values() if o["type"] == "USER_TABLE"),
        "view_count": sum(1 for o in objects.values() if o["type"] == "VIEW"),
        "total_rows_approx": sum(
            o["row_count"] or 0 for o in objects.values() if o["type"] == "USER_TABLE"
        ),
        "_objects_map": objects,  # internal for later steps
    }


# ── Step 3: content profile (deep on top tables) ─────────────────────────────


def _is_numeric_type(t: str) -> bool:
    t = (t or "").lower()
    return t in {
        "int",
        "bigint",
        "smallint",
        "tinyint",
        "decimal",
        "numeric",
        "money",
        "smallmoney",
        "float",
        "real",
        "bit",
    }


def _is_date_type(t: str) -> bool:
    t = (t or "").lower()
    return t in {"date", "datetime", "datetime2", "smalldatetime", "datetimeoffset", "time"}


def _is_text_type(t: str) -> bool:
    t = (t or "").lower()
    return t in {
        "varchar",
        "nvarchar",
        "char",
        "nchar",
        "text",
        "ntext",
        "sysname",
    }


def _pii_tags(col: str) -> list[str]:
    tags = []
    cl = col.lower()
    if "email" in cl or "e_mail" in cl:
        tags.append("email")
    if any(x in cl for x in ("phone", "mobile", "tel")):
        tags.append("phone")
    if any(x in cl for x in ("ssn", "passport", "aadhaar", "national_id")):
        tags.append("government_id")
    if any(x in cl for x in ("first_name", "last_name", "full_name", "customer_name", "contact_name")):
        tags.append("name")
    if "address" in cl or "street" in cl:
        tags.append("address")
    return tags


def _role_guess(col: str, typ: str) -> str:
    cl = col.lower()
    if _is_date_type(typ) or any(x in cl for x in ("date", "time", "_at", "created", "updated")):
        return "date (guess — verify)"
    if any(x in cl for x in ("amount", "price", "cost", "revenue", "sales", "value", "total")):
        return "measure/amount (guess — verify)"
    if any(x in cl for x in ("qty", "quantity", "qty_", "count", "units")):
        return "measure/quantity (guess — verify)"
    if cl.endswith("_id") or cl.endswith("id") or "code" in cl or "key" in cl:
        return "id/code (guess — verify)"
    if any(x in cl for x in ("name", "title", "description", "region", "status", "category", "type")):
        return "dimension (guess — verify)"
    if _is_numeric_type(typ):
        return "numeric (guess — verify)"
    return "attribute (guess — verify)"


def profile_table(obj: dict[str, Any]) -> dict[str, Any]:
    sch, name = obj["schema"], obj["name"]
    fq = _bracket(sch, name)
    result: dict[str, Any] = {
        "schema": sch,
        "name": name,
        "row_count": obj.get("row_count"),
        "columns": [],
        "date_range": None,
        "quality": [],
        "numbers_as_text": [],
        "dates_as_text": [],
    }
    # Sample rows (cast datetimeoffset — pyodbc ODBC type -155 unsupported)
    try:
        sample = _q(f"SELECT TOP ({SAMPLE_ROWS}) * FROM {fq}")
    except Exception as first_exc:  # noqa: BLE001
        try:
            select_parts: list[str] = []
            for col_meta in obj.get("columns") or []:
                cname = col_meta["name"]
                typ = str(col_meta.get("type_name") or "").lower()
                br = _col(cname)
                if typ in {"datetimeoffset", "datetimeoffset(7)"} or typ.startswith(
                    "datetimeoffset"
                ):
                    select_parts.append(f"CAST({br} AS datetime2) AS {br}")
                else:
                    select_parts.append(br)
            if not select_parts:
                raise first_exc
            sample = _q(
                f"SELECT TOP ({SAMPLE_ROWS}) {', '.join(select_parts)} FROM {fq}"
            )
            result["quality"].append(
                "sampled with CAST(datetimeoffset→datetime2) for pyodbc -155 (guess — verify)"
            )
        except Exception as exc:  # noqa: BLE001
            result["sample_error"] = f"{type(exc).__name__}: {exc}"
            # Still emit column shells from catalog so the table is not "empty profile".
            for col_meta in obj.get("columns") or []:
                cname = col_meta["name"]
                typ = str(col_meta["type_name"])
                needs_brackets = bool(
                    re.search(r"[^A-Za-z0-9_]", cname) or cname != cname.strip()
                )
                result["columns"].append(
                    {
                        "name": cname,
                        "type": typ,
                        "nullable": col_meta["nullable"],
                        "role": _role_guess(cname, typ),
                        "pii": _pii_tags(cname),
                        "needs_brackets": needs_brackets,
                        "null_pct_sample": None,
                        "approx_distinct_sample": None,
                        "min": None,
                        "max": None,
                        "avg": None,
                        "top_values": [],
                        "examples": [],
                        "flags": (["needs_brackets"] if needs_brackets else [])
                        + ["sample_failed"],
                    }
                )
            return result

    date_mins, date_maxs = [], []
    for col_meta in obj["columns"]:
        cname = col_meta["name"]
        typ = str(col_meta["type_name"])
        series = sample[cname] if cname in sample.columns else None
        needs_brackets = bool(
            re.search(r"[^A-Za-z0-9_]", cname) or cname != cname.strip()
        )
        entry: dict[str, Any] = {
            "name": cname,
            "type": typ,
            "nullable": col_meta["nullable"],
            "role": _role_guess(cname, typ),
            "pii": _pii_tags(cname),
            "needs_brackets": needs_brackets,
            "null_pct_sample": None,
            "approx_distinct_sample": None,
            "min": None,
            "max": None,
            "avg": None,
            "top_values": [],
            "examples": [],
            "flags": [],
        }
        if needs_brackets:
            entry["flags"].append("needs_brackets")
        if series is None:
            result["columns"].append(entry)
            continue
        n = len(series)
        nulls = int(series.isna().sum())
        entry["null_pct_sample"] = round(100.0 * nulls / n, 2) if n else None
        nonnull = series.dropna()
        entry["approx_distinct_sample"] = int(nonnull.nunique()) if len(nonnull) else 0
        examples = [mask_val(v, col=cname) for v in nonnull.head(5).tolist()]
        entry["examples"] = examples

        if _is_numeric_type(typ) and len(nonnull):
            try:
                nums = nonnull.astype(float)
                entry["min"] = float(nums.min())
                entry["max"] = float(nums.max())
                entry["avg"] = float(nums.mean())
                if (nums < 0).any() and any(
                    x in cname.lower() for x in ("qty", "quantity", "amount", "price")
                ):
                    result["quality"].append(
                        f"{cname}: negative values in sample (guess — verify)"
                    )
                    entry["flags"].append("negative_values")
            except Exception:  # noqa: BLE001
                pass

        if _is_date_type(typ) and len(nonnull):
            try:
                dts = nonnull
                entry["min"] = str(dts.min())
                entry["max"] = str(dts.max())
                date_mins.append(dts.min())
                date_maxs.append(dts.max())
                now_y = datetime.now(timezone.utc).year
                # future dates
                try:
                    if any(
                        getattr(x, "year", 0) and int(x.year) > now_y + 1
                        for x in dts.head(50)
                    ):
                        result["quality"].append(
                            f"{cname}: future-looking dates in sample (guess — verify)"
                        )
                        entry["flags"].append("future_dates")
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass

        if _is_text_type(typ) and len(nonnull):
            # top values if low card; full distinct list when ≤ PROFILE_VALUE_DISTINCT_MAX
            _dist_max = int(os.environ.get("PROFILE_VALUE_DISTINCT_MAX") or os.environ.get("AURIX_VALUE_DISTINCT_MAX") or 200)
            if entry["approx_distinct_sample"] and entry["approx_distinct_sample"] <= max(LOW_CARD_MAX, _dist_max):
                vc = nonnull.astype(str).value_counts()
                entry["top_values"] = [
                    {"value": mask_val(i, col=cname), "count": int(c)} for i, c in vc.head(10).items()
                ]
                if entry["approx_distinct_sample"] <= _dist_max:
                    entry["distinct_values"] = [mask_val(i, col=cname) for i in vc.index.tolist()[:_dist_max]]
            # numbers stored as text
            parsed = 0
            bad = []
            for v in nonnull.head(min(100, len(nonnull))):
                s = str(v).strip().replace(",", "")
                try:
                    float(s)
                    parsed += 1
                except Exception:  # noqa: BLE001
                    if len(bad) < 3:
                        bad.append(mask_val(v, col=cname))
            pct = 100.0 * parsed / max(1, min(100, len(nonnull)))
            if pct >= 70 and not any(x in cname.lower() for x in ("id", "code", "zip", "phone")):
                entry["flags"].append("numbers_stored_as_text")
                result["numbers_as_text"].append(
                    {
                        "column": cname,
                        "parse_pct_sample": round(pct, 1),
                        "bad_examples": bad,
                    }
                )
            # dates stored as text
            date_ok = 0
            formats = defaultdict(int)
            bad_d = []
            for v in nonnull.head(min(100, len(nonnull))):
                s = str(v).strip()
                ok = False
                for fmt, label in (
                    ("%Y-%m-%d", "YYYY-MM-DD"),
                    ("%Y/%m/%d", "YYYY/MM/DD"),
                    ("%d/%m/%Y", "DD/MM/YYYY"),
                    ("%m/%d/%Y", "MM/DD/YYYY"),
                    ("%d-%m-%Y", "DD-MM-YYYY"),
                    ("%Y-%m-%d %H:%M:%S", "YYYY-MM-DD HH:MM:SS"),
                ):
                    try:
                        datetime.strptime(s[:26], fmt)
                        formats[label] += 1
                        ok = True
                        break
                    except Exception:  # noqa: BLE001
                        continue
                if ok:
                    date_ok += 1
                elif len(bad_d) < 3 and any(ch.isdigit() for ch in s):
                    bad_d.append(mask_val(v, col=cname))
            dpct = 100.0 * date_ok / max(1, min(100, len(nonnull)))
            if dpct >= 60 and (
                "date" in cname.lower() or "time" in cname.lower() or dpct >= 85
            ):
                entry["flags"].append("dates_stored_as_text")
                top_fmt = max(formats, key=formats.get) if formats else "unknown"
                result["dates_as_text"].append(
                    {
                        "column": cname,
                        "parse_pct_sample": round(dpct, 1),
                        "format": top_fmt,
                        "bad_examples": bad_d,
                    }
                )

        result["columns"].append(entry)

    if date_mins and date_maxs:
        try:
            import pandas as pd

            earliest = min(pd.Timestamp(x) for x in date_mins)
            latest = max(pd.Timestamp(x) for x in date_maxs)
            result["date_range"] = {
                "earliest": str(earliest),
                "latest": str(latest),
            }
        except Exception:  # noqa: BLE001
            result["date_range"] = {
                "earliest": str(date_mins[0]),
                "latest": str(date_maxs[0]),
            }

    # PK duplicate check on sample if pk known
    if obj.get("pk_columns"):
        pkc = [c for c in obj["pk_columns"] if c in sample.columns]
        if pkc:
            dup = int(sample.duplicated(subset=pkc).sum())
            if dup:
                result["quality"].append(
                    f"PK {pkc}: {dup} duplicate rows in TOP {SAMPLE_ROWS} sample"
                )

    return result


def step_content(structure: dict[str, Any]) -> dict[str, Any]:
    objs = [o for o in structure["objects"] if o["type"] == "USER_TABLE"]
    objs_sorted = sorted(
        objs,
        key=lambda o: (o["row_count"] is not None, o["row_count"] or 0),
        reverse=True,
    )
    deep_keys = {(o["schema"], o["name"]) for o in objs_sorted[:DEEP_TOP_N]}
    # also include FK parents/refs
    for fk in structure.get("foreign_keys") or []:
        for side in ("parent", "ref"):
            parts = str(fk[side]).split(".", 1)
            if len(parts) == 2:
                deep_keys.add((parts[0], parts[1]))

    profiles = []
    numbers_as_text = []
    dates_as_text = []
    quality = []
    for o in objs_sorted:
        key = (o["schema"], o["name"])
        if key not in deep_keys:
            continue
        print(f"  profile {o['schema']}.{o['name']} rows={o.get('row_count')}", flush=True)
        p = profile_table(o)
        profiles.append(p)
        for x in p.get("numbers_as_text") or []:
            numbers_as_text.append({**x, "table": f"{o['schema']}.{o['name']}"})
        for x in p.get("dates_as_text") or []:
            dates_as_text.append({**x, "table": f"{o['schema']}.{o['name']}"})
        for q in p.get("quality") or []:
            quality.append(f"{o['schema']}.{o['name']}: {q}")
        time.sleep(0.05)  # light throttle

    return {
        "deep_profiled_tables": len(profiles),
        "profiles": profiles,
        "numbers_as_text": numbers_as_text,
        "dates_as_text": dates_as_text,
        "quality_issues": quality,
    }


# ── Inferred joins ───────────────────────────────────────────────────────────


def step_inferred_joins(structure: dict[str, Any], content: dict[str, Any]) -> list[dict]:
    """Same column name between tables; overlap ≥90% on sampled values."""
    profiles = {f"{p['schema']}.{p['name']}": p for p in content.get("profiles") or []}
    # Build value sets from examples/top for id-like columns
    col_values: dict[tuple[str, str], set[str]] = {}
    for p in content.get("profiles") or []:
        fq = f"{p['schema']}.{p['name']}"
        for c in p.get("columns") or []:
            if "id" not in c["name"].lower() and "code" not in c["name"].lower():
                continue
            vals = set()
            for e in c.get("examples") or []:
                if e and e != "NULL":
                    vals.add(str(e).lower())
            for tv in c.get("top_values") or []:
                vals.add(str(tv.get("value")).lower())
            if vals:
                col_values[(fq, c["name"].lower())] = vals

    # Also sample key columns from pairs of same name across top tables
    top = sorted(
        [o for o in structure["objects"] if o["type"] == "USER_TABLE"],
        key=lambda o: o.get("row_count") or 0,
        reverse=True,
    )[: min(25, DEEP_TOP_N)]

    name_index: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for o in top:
        for c in o["columns"]:
            cl = c["name"].lower()
            if cl.endswith("id") or cl.endswith("_id") or cl.endswith("code"):
                name_index[cl].append((o["schema"], o["name"], c["name"]))

    inferred = []
    declared = {
        (fk["parent"], fk["parent_column"].lower(), fk["ref"], fk["ref_column"].lower())
        for fk in structure.get("foreign_keys") or []
    }

    for cname, locs in name_index.items():
        if len(locs) < 2:
            continue
        for i in range(len(locs)):
            for j in range(i + 1, len(locs)):
                s1, t1, col1 = locs[i]
                s2, t2, col2 = locs[j]
                a = f"{s1}.{t1}"
                b = f"{s2}.{t2}"
                if (a, cname, b, cname) in declared or (b, cname, a, cname) in declared:
                    continue
                # fetch samples
                try:
                    df1 = _q(
                        f"SELECT DISTINCT TOP ({JOIN_SAMPLE}) {_col(col1)} AS v "
                        f"FROM {_bracket(s1, t1)} WHERE {_col(col1)} IS NOT NULL"
                    )
                    df2 = _q(
                        f"SELECT DISTINCT TOP ({JOIN_SAMPLE}) {_col(col2)} AS v "
                        f"FROM {_bracket(s2, t2)} WHERE {_col(col2)} IS NOT NULL"
                    )
                except Exception:  # noqa: BLE001
                    continue
                set1 = {str(x).lower() for x in df1["v"].tolist()}
                set2 = {str(x).lower() for x in df2["v"].tolist()}
                if not set1 or not set2:
                    continue
                inter = set1 & set2
                # overlap vs smaller set
                ratio = len(inter) / max(1, min(len(set1), len(set2)))
                if ratio >= 0.9 and len(inter) >= 3:
                    inferred.append(
                        {
                            "left": a,
                            "left_column": col1,
                            "right": b,
                            "right_column": col2,
                            "overlap_ratio": round(ratio, 3),
                            "sample_intersect": len(inter),
                            "kind": "inferred",
                            "note": "≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)",
                        }
                    )
    return inferred


# ── Step 4: meaning / glossary (heuristic guesses) ───────────────────────────


def step_meaning(structure: dict[str, Any], content: dict[str, Any]) -> dict[str, Any]:
    """Stub meanings only — real glossary/meanings come from enrich_from_datasets.py (LLM)."""
    table_meanings = []
    for p in content.get("profiles") or []:
        fq = f"{p['schema']}.{p['name']}"
        cols = p.get("columns") or []
        measures = [c["name"] for c in cols if "measure" in c.get("role", "")]
        dims = [c["name"] for c in cols if "dimension" in c.get("role", "")]
        dates = [c["name"] for c in cols if "date" in c.get("role", "")]
        table_meanings.append(
            {
                "table": fq,
                "purpose": f"(pending LLM enrich) table {fq} (guess — verify)",
                "one_row_means": "(pending LLM enrich) (guess — verify)",
                "main_date": dates[0] if dates else None,
                "measures": measures,
                "dimensions": dims,
                "example_questions": [],
            }
        )
    return {"tables": table_meanings, "glossary": {}}


# ── Step 5: Azure AI Search ──────────────────────────────────────────────────


def step_search() -> dict[str, Any]:
    out: dict[str, Any] = {
        "index_name": IN_Name,
        "endpoint_host": None,
        "document_count": None,
        "fields": [],
        "text_fields": [],
        "vector_fields": [],
        "semantic_configurations": [],
        "sample_topics": [],
        "errors": [],
    }
    ep = AZURE_SEARCH_SERVICE_ENDPOINT or ""
    out["endpoint_host"] = ep.split("//")[-1].split("/")[0] if ep else None
    if not azure_search_credential or not IN_Name or not ep:
        out["errors"].append("Search client not configured (missing endpoint/key/index)")
        return out
    try:
        from azure.search.documents.indexes import SearchIndexClient

        idx_client = SearchIndexClient(
            endpoint=ep, credential=azure_search_credential
        )
        index = idx_client.get_index(IN_Name)
        for f in index.fields:
            finfo = {
                "name": f.name,
                "type": str(f.type),
                "searchable": bool(getattr(f, "searchable", False)),
                "key": bool(getattr(f, "key", False)),
                "vector_search_dimensions": getattr(f, "vector_search_dimensions", None),
            }
            out["fields"].append(finfo)
            if finfo["vector_search_dimensions"]:
                out["vector_fields"].append(f.name)
            elif finfo["searchable"] and "String" in str(f.type):
                out["text_fields"].append(f.name)
        sem = getattr(index, "semantic_search", None)
        if sem and getattr(sem, "configurations", None):
            out["semantic_configurations"] = [c.name for c in sem.configurations]
        # doc count via search
        from azure.search.documents import SearchClient

        sc = SearchClient(endpoint=ep, index_name=IN_Name, credential=azure_search_credential)
        try:
            out["document_count"] = sc.get_document_count()
        except Exception as exc:  # noqa: BLE001
            out["errors"].append(f"get_document_count: {exc}")
        # sample 20
        results = list(sc.search(search_text="*", top=20, include_total_count=True))
        blobs = []
        for doc in results:
            # pick searchable text-ish fields
            parts = []
            for tf in out["text_fields"][:4]:
                v = doc.get(tf)
                if v:
                    parts.append(str(v)[:200])
            text = " | ".join(parts)[:400]
            text = _EMAIL.sub("****", text)
            blobs.append(text)
        # Topics filled by enrich_from_datasets.py (LLM over docs); store masked snippets only.
        out["sample_topics"] = []
        out["sample_snippets_masked"] = blobs[:5]
        out["topics_note"] = "Run scripts/enrich_from_datasets.py for LLM topic summary."
    except Exception as exc:  # noqa: BLE001
        out["errors"].append(f"{type(exc).__name__}: {exc}")
    return out


# ── Writers ──────────────────────────────────────────────────────────────────


def build_profile(access, structure, content, inferred, meaning, search) -> dict[str, Any]:
    objs = [
        {
            k: v
            for k, v in o.items()
            if k != "_objects_map"
        }
        for o in structure["objects"]
    ]
    # strip internal
    structure_public = {k: v for k, v in structure.items() if k != "_objects_map"}
    structure_public["objects"] = objs
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generator": "scripts/profile_database.py",
        "access": access,
        "structure": structure_public,
        "content": {
            k: v
            for k, v in content.items()
            if k != "profiles"
        },
        "profiles": content.get("profiles"),
        "inferred_joins": inferred,
        "meaning": meaning,
        "search": search,
        "config": {
            "SAMPLE_ROWS": SAMPLE_ROWS,
            "DEEP_TOP_N": DEEP_TOP_N,
            "QUERY_TIMEOUT": QUERY_TIMEOUT,
        },
    }
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    payload["data_hash"] = hashlib.sha256(raw).hexdigest()[:16]
    return payload


def write_markdown(profile: dict[str, Any]) -> str:
    access = profile["access"]
    structure = profile["structure"]
    content = profile["content"]
    meaning = profile["meaning"]
    search = profile["search"]
    lines: list[str] = []
    lines.append("# DATA GUIDE (live profile)")
    lines.append("")
    lines.append(f"Generated: `{profile['generated_at']}` · hash `{profile['data_hash']}`")
    lines.append("")
    lines.append("## Overview")
    lines.append("")
    lines.append(
        f"- Database: `{access.get('database_name')}` · login `{access.get('login_name')}` "
        f"(password never logged)"
    )
    lines.append(
        f"- User tables: **{structure.get('user_table_count')}** · views: "
        f"**{structure.get('view_count')}** · approx rows: "
        f"**{structure.get('total_rows_approx')}**"
    )
    lines.append(
        f"- Deep content profile on top **{content.get('deep_profiled_tables')}** tables "
        f"(config `PROFILE_DEEP_TOP_N={DEEP_TOP_N}`)."
    )
    lines.append("- Meanings and glossary entries marked **(guess — verify)**.")
    lines.append("")
    lines.append("## Access & permissions")
    lines.append("")
    lines.append(f"| Field | Value |")
    lines.append(f"|-------|-------|")
    for k in (
        "database_name",
        "login_name",
        "user_name",
        "product_version",
        "edition",
        "collation",
    ):
        lines.append(f"| {k} | {access.get(k)} |")
    lines.append(f"| database_roles | {access.get('database_roles')} |")
    lines.append(f"| size | {access.get('size')} |")
    lines.append(f"| permission_probes | `{access.get('permission_probes')}` |")
    lines.append(f"| appears_read_only_role | {access.get('appears_read_only_role')} |")
    if access.get("blocks"):
        lines.append("")
        lines.append("**Blocks / warnings:**")
        for b in access["blocks"]:
            lines.append(f"- {b}")
    lines.append("")
    lines.append("## Schemas & tables")
    lines.append("")
    lines.append("### Counts by schema")
    for sch, n in sorted((structure.get("table_count_by_schema") or {}).items()):
        lines.append(f"- `{sch}`: {n} objects")
    lines.append("")
    lines.append(
        f"Empty tables ({len(structure.get('empty_tables') or [])}): "
        + ", ".join(f"`{t}`" for t in (structure.get("empty_tables") or [])[:40])
        + (" …" if len(structure.get("empty_tables") or []) > 40 else "")
    )
    lines.append("")
    lines.append("### Clone / duplicate column signatures")
    for cl in structure.get("clones") or []:
        lines.append(
            f"- Likely main `{cl['likely_main']}` among "
            + ", ".join(
                f"`{t['table']}`({t['row_count']})" for t in cl["tables"]
            )
            + f" — {cl['note']}"
        )
    lines.append("")

    # Per deep-profiled table sections
    prof_map = {f"{p['schema']}.{p['name']}": p for p in profile.get("profiles") or []}
    for o in sorted(
        [x for x in structure["objects"] if x["type"] == "USER_TABLE"],
        key=lambda x: -(x.get("row_count") or 0),
    ):
        fq = f"{o['schema']}.{o['name']}"
        lines.append(f"### `{fq}`")
        lines.append("")
        p = prof_map.get(fq)
        meaning_row = next(
            (m for m in meaning.get("tables") or [] if m["table"] == fq), None
        )
        if meaning_row:
            lines.append(f"- **Purpose:** {meaning_row['purpose']}")
            lines.append(f"- **One row:** {meaning_row['one_row_means']}")
        lines.append(f"- **Rows (approx):** {o.get('row_count')}")
        lines.append(f"- **Columns:** {len(o.get('columns') or [])}")
        if p and p.get("date_range"):
            lines.append(
                f"- **Date range (sample):** {p['date_range'].get('earliest')} → "
                f"{p['date_range'].get('latest')}"
            )
        lines.append(f"- **PK:** {o.get('pk_columns') or '(none detected)'}")
        if p:
            lines.append("")
            lines.append(
                "| name | type | meaning | unit | flags | example values |"
            )
            lines.append("|------|------|---------|------|-------|----------------|")
            for c in p.get("columns") or []:
                flags = ",".join(c.get("flags") or []) + (
                    ";PII:" + ",".join(c["pii"]) if c.get("pii") else ""
                )
                ex = "; ".join(c.get("examples") or [])[:60]
                lines.append(
                    f"| {c['name']} | {c['type']} | {c.get('role')} | "
                    f"{'(guess — verify)'} | {flags or '-'} | {ex} |"
                )
        else:
            lines.append("")
            lines.append(
                f"_Structure only (not in deep-profile top {DEEP_TOP_N}). "
                f"Columns: "
                + ", ".join(c["name"] for c in (o.get("columns") or [])[:30])
                + ("…" if len(o.get("columns") or []) > 30 else "")
                + "_"
            )
        if meaning_row:
            lines.append("")
            lines.append("Example questions:")
            for q in meaning_row.get("example_questions") or []:
                lines.append(f"- {q}")
        lines.append("")

    lines.append("## How tables connect")
    lines.append("")
    lines.append("### Declared foreign keys")
    for fk in structure.get("foreign_keys") or []:
        lines.append(
            f"- `{fk['parent']}.{fk['parent_column']}` → "
            f"`{fk['ref']}.{fk['ref_column']}` ({fk['name']})"
        )
    if not structure.get("foreign_keys"):
        lines.append("- (none found)")
    lines.append("")
    lines.append("### Inferred joins (≥90% sample overlap)")
    for ij in profile.get("inferred_joins") or []:
        lines.append(
            f"- `{ij['left']}.{ij['left_column']}` ↔ "
            f"`{ij['right']}.{ij['right_column']}` "
            f"overlap={ij['overlap_ratio']} — {ij['note']}"
        )
    lines.append("")
    lines.append("### Mermaid ER (declared FKs + top inferred)")
    lines.append("```mermaid")
    lines.append("erDiagram")
    seen = set()
    for fk in (structure.get("foreign_keys") or [])[:40]:
        a = fk["parent"].replace(".", "_").replace("-", "_")
        b = fk["ref"].replace(".", "_").replace("-", "_")
        if (a, b) in seen:
            continue
        seen.add((a, b))
        lines.append(f"  {a} }}o--|| {b} : fk")
    for ij in (profile.get("inferred_joins") or [])[:20]:
        a = ij["left"].replace(".", "_").replace("-", "_")
        b = ij["right"].replace(".", "_").replace("-", "_")
        if (a, b) in seen or (b, a) in seen:
            continue
        seen.add((a, b))
        lines.append(f"  {a} }}o--o| {b} : inferred")
    lines.append("```")
    lines.append("")

    lines.append("## Business glossary")
    lines.append("")
    for term, g in (meaning.get("glossary") or {}).items():
        lines.append(f"### {term}")
        lines.append(f"- **Pick:** `{g.get('pick')}` — {g.get('why')}")
        for c in g.get("candidates") or []:
            lines.append(
                f"  - candidate `{c['table_column']}` score={c['score']} role={c.get('role')}"
            )
        lines.append("")

    lines.append("## Data quality issues")
    lines.append("")
    for q in (content.get("quality_issues") or [])[:50]:
        lines.append(f"- {q}")
    lines.append("")
    lines.append("### Numbers stored as text")
    for x in content.get("numbers_as_text") or []:
        lines.append(
            f"- `{x['table']}.{x['column']}` parse≈{x['parse_pct_sample']}% "
            f"bad={x.get('bad_examples')}"
        )
    lines.append("")
    lines.append("### Dates stored as text")
    for x in content.get("dates_as_text") or []:
        lines.append(
            f"- `{x['table']}.{x['column']}` format={x.get('format')} "
            f"parse≈{x['parse_pct_sample']}%"
        )
    lines.append("")

    lines.append("## Documents (Azure AI Search)")
    lines.append("")
    lines.append(f"- Index: `{search.get('index_name')}`")
    lines.append(f"- Endpoint host: `{search.get('endpoint_host')}`")
    lines.append(f"- Document count: {search.get('document_count')}")
    lines.append(f"- Text fields: {search.get('text_fields')}")
    lines.append(f"- Vector fields: {search.get('vector_fields')}")
    lines.append(f"- Semantic configs: {search.get('semantic_configurations')}")
    lines.append(f"- Topic hints from 20-doc sample: {search.get('sample_topics')}")
    if search.get("errors"):
        lines.append(f"- Errors: {search['errors']}")
    lines.append("")

    lines.append("## Open questions for me")
    lines.append("")
    lines.append(
        "1. Which Orders (or clone) table is the **canonical** fact table for "
        "`COUNT(*)` / revenue? (several share similar columns)"
    )
    lines.append(
        "2. Confirm glossary picks for **stock** and **sales** "
        "(see Business glossary — currently guess — verify)."
    )
    lines.append(
        "3. Are empty tables safe to ignore for NL→SQL, or are they staging?"
    )
    lines.append(
        "4. Currency / unit for amount columns (USD? local?) — not in schema."
    )
    lines.append(
        "5. Document index: which field is authoritative for citations "
        f"(text fields={search.get('text_fields')})?"
    )
    lines.append(
        "6. Any schemas that must be **excluded** from the agent allowlist?"
    )
    lines.append(
        "7. Confirm login should remain read-only; any missing SELECT on views?"
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    print("STEP 1 access…", flush=True)
    access = step_access()
    print(
        f"  db={access.get('database_name')} login={access.get('login_name')} "
        f"roles={access.get('database_roles')}",
        flush=True,
    )

    print("STEP 2 structure…", flush=True)
    structure = step_structure()
    print(
        f"  tables={structure['user_table_count']} views={structure['view_count']} "
        f"rows≈{structure['total_rows_approx']} clones={len(structure['clones'])}",
        flush=True,
    )

    print("STEP 3 content…", flush=True)
    content = step_content(structure)

    print("STEP 3b inferred joins…", flush=True)
    inferred = step_inferred_joins(structure, content)
    print(f"  inferred={len(inferred)}", flush=True)

    print("STEP 4 meaning…", flush=True)
    meaning = step_meaning(structure, content)

    print("STEP 5 search…", flush=True)
    search = step_search()
    print(
        f"  index={search.get('index_name')} docs={search.get('document_count')}",
        flush=True,
    )

    profile = build_profile(access, structure, content, inferred, meaning, search)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    # drop heavy internal before write already done
    OUT_JSON.write_text(json.dumps(profile, indent=2, default=str), encoding="utf-8")
    OUT_MD.write_text(write_markdown(profile), encoding="utf-8")
    print(f"Wrote {OUT_JSON}", flush=True)
    print(f"Wrote {OUT_MD}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

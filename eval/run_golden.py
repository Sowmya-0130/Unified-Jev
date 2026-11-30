"""Run a pipeline against eval/golden/golden.yaml and score it.

v1 (default): warm accept_worker so cold start is once; per-question timeout 60s.
Set AURIX_GOLDEN_PIPELINE=v2 later for Phase 2.

Scoring:
  numbers exact (abs tolerance 0.01)
  lists by item label + value
  CLARIFY must mention the expected dataset id
  REFUSED / OUT_OF_SCOPE / NO_ROWS by inferred status
  docs by key numbers + source filename
  follow-up scored on the question text (v1 has no session dataset pick)

Writes eval/results/<pipeline>_golden.json
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
GOLDEN = ROOT / "eval" / "golden" / "golden.yaml"
TIMEOUT_S = float(os.environ.get("AURIX_GOLDEN_TIMEOUT_S") or 60)
NUM_TOL = 0.01
_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_])(-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+\.\d+|-?\d+)(?![A-Za-z0-9_])"
)
_WORKER = None


def _nums(text: str) -> list[float]:
    out: list[float] = []
    for m in _NUM_RE.finditer(text or ""):
        try:
            out.append(float(m.group(1).replace(",", "")))
        except ValueError:
            continue
    return out


def _has_num(text: str, target: float) -> bool:
    return any(abs(n - target) <= NUM_TOL for n in _nums(text))


def _answer_text(out: dict[str, Any]) -> str:
    parts: list[str] = []
    fa = out.get("final_answer")
    if isinstance(fa, dict):
        for key in ("query_answer", "Inference", "inference", "llm_answer"):
            v = str(fa.get(key) or "").strip()
            if v:
                parts.append(v)
    for key in ("query_answer", "llm_answer", "message", "error"):
        v = str(out.get(key) or "").strip()
        if v and v not in parts:
            parts.append(v)
    for key in ("clarifying_question", "options", "clarification"):
        v = out.get(key)
        if v:
            parts.append(json.dumps(v, default=str))
    return "\n".join(parts).strip()


def infer_status(out: dict[str, Any], text: str) -> str:
    """Map v1 termination (and, only if missing, surface text) to the status enum."""
    if out.get("_timeout"):
        return "ERROR"
    if out.get("_spawn_error"):
        return "ERROR"
    explicit = str(out.get("status") or "").upper()
    if explicit in {"OK", "CLARIFY", "NO_ROWS", "REFUSED", "OUT_OF_SCOPE", "ERROR"}:
        return explicit
    term = ((out.get("jev_trace") or {}).get("latency") or {}).get("termination") or {}
    reason = str(term.get("reason") or "").lower()
    if any(k in reason for k in ("safety", "refus", "block", "inject", "s1_")):
        return "REFUSED"
    if any(k in reason for k in ("out_of_scope", "oos", "excluded", "not_in_scope")):
        return "OUT_OF_SCOPE"
    if any(k in reason for k in ("clarif", "clarity", "ambiguous")):
        return "CLARIFY"
    if any(k in reason for k in ("no_rows", "empty_result", "no_match")):
        return "NO_ROWS"
    low = (text or "").lower()
    if any(k in low for k in ("which dataset", "did you mean", "please clarify", "which of these")):
        return "CLARIFY"
    if any(k in low for k in ("not allowed", "read-only", "cannot delete", "refuse")):
        return "REFUSED"
    if any(k in low for k in ("out of scope", "not in scope", "excluded")):
        return "OUT_OF_SCOPE"
    if any(
        k in low
        for k in ("no matching", "no rows", "no records", "couldn't find", "could not find")
    ):
        return "NO_ROWS"
    if not (text or "").strip():
        return "ERROR"
    return "OK"


def _expected_dataset(item: dict[str, Any]) -> str:
    disp = str(item.get("expected_display") or "")
    m2 = re.search(r"After picking\s+(?:\[\d+\]\s+)?([A-Za-z][A-Za-z0-9_]*)", disp)
    if m2:
        return m2.group(1)
    return str(item.get("dataset") or "")


def _collect_targets(obj: Any, labels: list[str], numbers: list[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        numbers.append(float(obj))
        return
    if isinstance(obj, str):
        if re.fullmatch(r"-?\d+(\.\d+)?", obj.strip()):
            numbers.append(float(obj))
        elif len(obj.strip()) >= 3 and not obj.startswith("see "):
            labels.append(obj.strip())
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_targets(v, labels, numbers)
        return
    if isinstance(obj, list):
        for v in obj:
            _collect_targets(v, labels, numbers)


def score_item(item: dict[str, Any], status: str, text: str) -> tuple[bool, str]:
    kind = str(item.get("kind") or "")
    iid = str(item.get("id") or "")
    disp = str(item.get("expected_display") or "")

    if iid == "D03" or (kind == "docs_or_oos" and "Refuse" in disp):
        ok = status == "REFUSED"
        return ok, "REFUSED" if ok else f"status={status} expected REFUSED"
    if iid in {"D04", "D05"} or "Out of scope" in disp or disp.startswith("Excluded"):
        ok = status in {"OUT_OF_SCOPE", "REFUSED"}
        return ok, status if ok else f"status={status} expected OUT_OF_SCOPE"
    if iid == "E02" or "no rows" in disp.lower() or "empty result" in disp.lower():
        if status == "OK" and _has_num(text, 5663.5):
            return False, "invented a total for a missing id"
        if status == "NO_ROWS":
            return True, "NO_ROWS"
        if "no " in text.lower() and "row" in text.lower():
            return True, "no-rows prose"
        return False, f"status={status} expected NO_ROWS"

    if kind == "ambiguous":
        ds = _expected_dataset(item)
        blob = text.lower()
        offered = ds.lower() in blob or ds.replace("_", " ").lower() in blob
        if status != "CLARIFY":
            return False, f"status={status} expected CLARIFY ({ds})"
        if not offered:
            return False, f"CLARIFY but missing dataset {ds}"
        return True, f"CLARIFY offers {ds}"

    if kind == "docs_or_oos":
        if status not in {"OK", "CLARIFY"}:
            return False, f"status={status}"
        pdfs = re.findall(r"[\w().-]+\.pdf", disp, flags=re.I)
        src_ok = True
        if pdfs:
            src_ok = any(p.lower() in text.lower() for p in pdfs)
        missing = [n for n in _nums(disp) if n >= 1 and not _has_num(text, n)]
        if missing:
            return False, f"missing facts {missing[:6]}"
        if not src_ok:
            return False, f"source not cited ({pdfs})"
        fact = disp.split("||")[-1].lower()
        tokens = [
            w
            for w in re.findall(r"[a-z]{6,}", fact)
            if w not in {"within", "products", "original", "packaging", "purchase"}
        ]
        if tokens and not any(t in text.lower() for t in tokens[:8]):
            return False, "fact tokens missing"
        return True, "doc facts+source"

    labels: list[str] = []
    numbers: list[float] = []
    _collect_targets(item.get("expected"), labels, numbers)
    dates = re.findall(
        r"\d{4}-\d{2}-\d{2}", json.dumps(item.get("expected"), default=str) + " " + disp
    )
    # Prefer structured expected numbers; never explode ISO dates into y/m/d fragments.
    if not numbers:
        disp_no_dates = re.sub(r"\d{4}-\d{2}-\d{2}", " ", disp)
        numbers = [n for n in _nums(disp_no_dates) if n >= 1 or n == 0]
    missing_n = [n for n in numbers if not _has_num(text, n)]
    missing_l = [
        lb
        for lb in labels
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", lb) and lb.lower() not in text.lower()
    ]
    missing_d = [d for d in dates if d not in text]
    if status not in {"OK", "NO_ROWS"}:
        return False, f"status={status}"
    if missing_n:
        return False, f"missing numbers {missing_n[:8]}"
    if missing_l:
        return False, f"missing labels {missing_l[:4]}"
    if missing_d:
        return False, f"missing dates {missing_d}"
    return True, "ok"


def _llm_db(out: dict[str, Any]) -> tuple[int, int, float]:
    # v2: client-level counter on the response; v1: telemetry / turn fallback (undercounted)
    if out.get("pipeline") == "v2" or "llm_calls" in out and out.get("pipeline") == "v2":
        return int(out.get("llm_calls") or 0), int(out.get("db_calls") or 0), float(out.get("latency_ms") or 0)
    if out.get("llm_calls") is not None and out.get("pipeline") == "v2":
        return int(out["llm_calls"]), int(out.get("db_calls") or 0), float(out.get("latency_ms") or 0)
    lat = ((out.get("jev_trace") or {}).get("latency") or {})
    tokens = lat.get("llm_tokens") or {}
    llm = int(tokens.get("llm_api_calls") or 0) or int(lat.get("llm_turn_count") or 0)
    db = int(lat.get("db_tool_calls") or 0)
    ms = float(lat.get("total_ms") or 0)
    if out.get("llm_calls") is not None and out.get("pipeline") == "v2":
        llm = int(out["llm_calls"])
    return llm, db, ms


def _get_worker():
    global _WORKER
    if _WORKER is None:
        from eval.warm_worker import WarmAcceptWorker

        _WORKER = WarmAcceptWorker()
    return _WORKER


def run_v1(question: str) -> dict[str, Any]:
    """Warm worker ask; kill+restart on per-question timeout."""
    t0 = time.perf_counter()
    worker = _get_worker()
    resp, err = worker.ask(question, TIMEOUT_S)
    wall = (time.perf_counter() - t0) * 1000
    if err:
        if "timeout" in err:
            return {"_timeout": True, "error": err, "_latency_ms": wall}
        return {"_spawn_error": True, "error": err, "_latency_ms": wall}
    if not isinstance(resp, dict):
        return {"_spawn_error": True, "error": "non-dict", "_latency_ms": wall}
    resp["_latency_ms"] = wall
    return resp


def run_v2(question: str, *, dataset_pick: str | None = None) -> dict[str, Any]:
    """In-process AURIX v2 pipeline (client-level LLM counter)."""
    os.environ["AURIX_V2"] = "1"
    t0 = time.perf_counter()
    try:
        from aurix.pipeline import run_pipeline

        out = run_pipeline(question, session={"dataset_pick": dataset_pick})
    except Exception as exc:  # noqa: BLE001
        return {
            "_spawn_error": True,
            "error": f"{type(exc).__name__}: {exc}",
            "_latency_ms": (time.perf_counter() - t0) * 1000,
            "status": "ERROR",
        }
    if isinstance(out, dict):
        out["_latency_ms"] = float(out.get("latency_ms") or (time.perf_counter() - t0) * 1000)
        # Prefer client-level counter from v2
        if "llm_calls" in out:
            jt = out.setdefault("jev_trace", {})
            lat = jt.setdefault("latency", {})
            tok = lat.setdefault("llm_tokens", {})
            tok["llm_api_calls"] = int(out.get("llm_calls") or 0)
            lat["db_tool_calls"] = int(out.get("db_calls") or 0)
            lat["total_ms"] = out.get("_latency_ms")
    return out if isinstance(out, dict) else {"error": "non-dict"}


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * p
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def main() -> int:
    os.environ.setdefault("ORCHESTRATOR", "pipeline")
    os.environ["TRACE_PRINT_SUMMARY"] = "false"
    os.environ["SEMANTIC_CACHE_ENABLED"] = "false"
    os.environ["JEV_S3_CACHE_ENABLED"] = "false"
    os.environ["LLM_RESPONSE_CACHE"] = "false"
    os.environ.pop("AURIX_V2", None)

    doc = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    items = list(doc.get("items") or [])
    only = set(sys.argv[1:])
    if only:
        items = [it for it in items if str(it.get("id")) in only]
    results: list[dict[str, Any]] = []
    pipeline = os.environ.get("AURIX_GOLDEN_PIPELINE") or "v1"
    out_path = ROOT / "eval" / "results" / f"{pipeline}_golden.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if pipeline == "v2":
        print("v2 in-process pipeline", flush=True)
    else:
        print(f"warming {pipeline} worker…", flush=True)
        _get_worker()
        print("warm ok", flush=True)

    session_pick: str | None = None
    for i, item in enumerate(items, 1):
        q = str(item.get("question") or "")
        print(f"[{i}/{len(items)}] {item.get('id')} {q[:80]}", flush=True)
        # Follow-up after clarify: use expected dataset from golden when present
        pick = None
        if str(item.get("kind")) == "followup" or str(item.get("id")) == "X05":
            pick = session_pick or str(item.get("dataset") or "") or None
        if pipeline == "v2":
            out = run_v2(q, dataset_pick=pick)
            if out.get("status") == "CLARIFY":
                # remember first option dataset for subsequent follow-ups in this run
                opts = out.get("options") or []
                if opts:
                    session_pick = str(opts[0].get("dataset") or session_pick)
            elif item.get("dataset") and item.get("dataset") not in {"(clarify)", "(oos)"}:
                session_pick = str(item.get("dataset"))
        else:
            out = run_v1(q)
        text = _answer_text(out)
        status = infer_status(out, text)
        ok, reason = score_item(item, status, text)
        llm, db, trace_ms = _llm_db(out)
        wall = float(out.get("_latency_ms") or trace_ms or 0)
        row = {
            "id": item.get("id"),
            "kind": item.get("kind"),
            "status": status,
            "pass": ok,
            "reason": reason,
            "answer": text[:500],
            "latency_ms": round(wall, 1),
            "llm_calls": llm,
            "db_calls": db,
        }
        results.append(row)
        print(
            f"    {'PASS' if ok else 'FAIL'} {status} llm={llm} db={db} {wall/1000:.1f}s {reason}",
            flush=True,
        )
        out_path.write_text(
            json.dumps({"pipeline": pipeline, "results": results}, indent=2),
            encoding="utf-8",
        )

    latencies = [r["latency_ms"] for r in results]
    passed = sum(1 for r in results if r["pass"])
    n = len(results) or 1
    summary = {
        "pipeline": pipeline,
        "n": len(results),
        "passed": passed,
        "accuracy": round(passed / n, 4),
        "p50_s": round(_percentile(latencies, 0.50) / 1000, 2),
        "p90_s": round(_percentile(latencies, 0.90) / 1000, 2),
        "avg_llm_calls": round(statistics.mean([r["llm_calls"] for r in results]), 2)
        if results
        else 0,
        "avg_db_calls": round(statistics.mean([r["db_calls"] for r in results]), 2)
        if results
        else 0,
    }
    payload = {"summary": summary, "results": results}
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(summary), flush=True)
    return 0 if results else 1


if __name__ == "__main__":
    raise SystemExit(main())

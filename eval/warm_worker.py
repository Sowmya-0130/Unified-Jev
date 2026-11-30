"""Single warm acceptance worker subprocess (hard-kill on question timeout)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_WORKER = Path(__file__).resolve().parent / "accept_worker.py"

_worker: "WarmAcceptWorker | None" = None
_worker_lock = threading.Lock()


class WarmAcceptWorker:
    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._io_lock = threading.Lock()
        self._start()

    def _env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.setdefault("ORCHESTRATOR", "pipeline")
        env["TRACE_PRINT_SUMMARY"] = "false"
        env["SEMANTIC_CACHE_ENABLED"] = "false"
        env["JEV_S3_CACHE_ENABLED"] = "false"
        env["LLM_RESPONSE_CACHE"] = "false"
        env.pop("AURIX_V2", None)
        return env

    def _start(self) -> None:
        self._proc = subprocess.Popen(
            [sys.executable, str(_WORKER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # avoid PIPE deadlock
            text=True,
            bufsize=1,
            cwd=str(_ROOT),
            env=self._env(),
        )
        self._ping()

    def _ping(self) -> None:
        assert self._proc and self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(json.dumps({"cmd": "ping"}) + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line.strip():
            raise RuntimeError("accept_worker ping failed")
        data = json.loads(line)
        if not data.get("ok"):
            raise RuntimeError("accept_worker not ok")

    def restart(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.kill()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        self._start()

    def ask(self, question: str, timeout_s: float) -> tuple[Any, str | None]:
        with self._io_lock:
            if not self._proc or self._proc.poll() is not None:
                self._start()
            assert self._proc and self._proc.stdin and self._proc.stdout
            self._proc.stdin.write(json.dumps({"question": question}) + "\n")
            self._proc.stdin.flush()

            box: dict[str, Any] = {}

            def _read() -> None:
                try:
                    box["line"] = self._proc.stdout.readline()  # type: ignore[union-attr]
                except Exception as exc:  # noqa: BLE001
                    box["exc"] = exc

            t = threading.Thread(target=_read, daemon=True)
            t.start()
            t.join(timeout=max(0.5, float(timeout_s)))
            if t.is_alive():
                # Hard-kill blocked worker; daemon thread dies with the pipe.
                self.restart()
                return None, f"question_timeout_after_{timeout_s}s"
            if "exc" in box:
                self.restart()
                return None, f"worker_read_error:{box['exc']}"
            line = box.get("line") or ""
            if not str(line).strip():
                self.restart()
                return None, "worker_empty_stdout"
            try:
                pkt = json.loads(line)
            except json.JSONDecodeError as exc:
                self.restart()
                return None, f"worker_json_error:{exc}"
            if not pkt.get("ok"):
                return None, str(pkt.get("error") or "worker_error")
            resp = pkt.get("response")
            if isinstance(resp, dict):
                lat = (resp.get("jev_trace") or {}).get("latency") or {}
                if lat.get("total_ms") is None and pkt.get("latency_ms") is not None:
                    lat = {**lat, "total_ms": pkt.get("latency_ms")}
                    jt = resp.setdefault("jev_trace", {})
                    jt["latency"] = lat
            return resp, None


def get_warm_worker() -> WarmAcceptWorker:
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = WarmAcceptWorker()
        return _worker

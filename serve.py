"""Start AURIX with the backend already warm.

    python serve.py              (instead of: streamlit run main.py)
    python serve.py --port 8502

Warm-up (DB pool, LLM client, embeddings, document index, JEV) runs FIRST, in this same process,
then the Streamlit server starts. The first user never waits for warm-up, and a keep-warm thread
keeps JEV and the DB connections hot between questions.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    port = 8501
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])

    from core.api import warm_runtime
    from core.keepwarm import start_keepwarm

    t0 = time.perf_counter()
    print("AURIX: warming backend (DB pool, LLM, embeddings, documents, JEV)…", flush=True)
    report = warm_runtime()
    print(json.dumps(report, indent=2, default=str), flush=True)
    jev = report.get("jev")
    if not (isinstance(jev, dict) and jev.get("s1") == "ok"):
        print("WARNING: JEV S1 is not answering — questions will be refused until it recovers.", flush=True)
    print(f"AURIX: backend warm in {time.perf_counter() - t0:.1f}s — starting UI on http://localhost:{port}", flush=True)
    start_keepwarm()

    from streamlit.web import bootstrap

    flags = {"server_port": port, "server_headless": True}
    bootstrap.load_config_options(flag_options=flags)
    bootstrap.run(str(ROOT / "main.py"), False, [], flags)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

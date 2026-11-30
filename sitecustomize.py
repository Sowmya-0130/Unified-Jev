"""Start AURIX v2 warming as soon as the Streamlit CLI process starts."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
_START_LOCK = threading.Lock()
_STARTED = False


def _is_streamlit_app() -> bool:
    if Path.cwd().resolve() != _ROOT:
        return False
    args = [str(arg).replace("\\", "/").lower() for arg in sys.argv]
    has_cli = any(Path(arg).name in {"streamlit", "streamlit.exe"} for arg in args[:3])
    has_run = "run" in args
    has_main = any(Path(arg).name == "main.py" for arg in args)
    if not (has_cli and has_run and has_main):
        return False

    from dotenv import load_dotenv

    load_dotenv(_ROOT / ".env", override=True)
    return os.getenv("AURIX_V2", "1").strip().lower() in {"1", "true", "yes", "on"}


def _prewarm() -> None:
    started = time.perf_counter()
    try:
        from aurix.pipeline import warm_runtime

        warm_runtime()
    except Exception as exc:  # noqa: BLE001
        print(f"[AURIX v2] server pre-warm failed ({type(exc).__name__})", flush=True)
    else:
        elapsed = time.perf_counter() - started
        print(f"[AURIX v2] server pre-warm ready ({elapsed:.2f}s)", flush=True)


if _is_streamlit_app():
    with _START_LOCK:
        if not _STARTED:
            _STARTED = True
            threading.Thread(
                target=_prewarm,
                name="aurix-v2-server-prewarm",
                daemon=True,
            ).start()

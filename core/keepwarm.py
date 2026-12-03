"""Keep the backend hot between questions.

The DB pool already pings idle connections (integrations/sql_pool.py). This thread additionally
re-checks JEV S1/S4 every AURIX_KEEPWARM_S seconds (default 240) so the HTTPS connection and the
JEV circuit state stay fresh, and logs loudly if JEV stops answering (questions would be refused).
"""
from __future__ import annotations

import logging
import os
import threading
import time

log = logging.getLogger("aurix.keepwarm")
_STARTED = False
_LOCK = threading.Lock()


def start_keepwarm() -> None:
    global _STARTED
    interval = float(os.environ.get("AURIX_KEEPWARM_S", "240") or 0)
    with _LOCK:
        if _STARTED or interval <= 0:
            return
        _STARTED = True

    def loop() -> None:
        from core import runtime
        from core.warmup import warm_jev

        while True:
            time.sleep(interval)
            try:
                report = runtime.run(warm_jev(), timeout=20)
                if report.get("s1") != "ok":
                    log.error("keep-warm: JEV S1 not answering (%s) — questions are being refused", report.get("s1"))
            except Exception as exc:  # noqa: BLE001
                log.warning("keep-warm ping failed: %s", type(exc).__name__)

    threading.Thread(target=loop, name="aurix-keepwarm", daemon=True).start()

"""Pipeline outcome status — never detect outcomes by English text matching."""
from __future__ import annotations

from enum import Enum


class Status(str, Enum):
    OK = "OK"
    CLARIFY = "CLARIFY"
    NO_ROWS = "NO_ROWS"
    REFUSED = "REFUSED"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    ERROR = "ERROR"

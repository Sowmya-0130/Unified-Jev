"""String normalization for dataset/table name matching (data-driven, no business words)."""
from __future__ import annotations

import re


def norm_key(text: str) -> str:
    """Lowercase; strip spaces, underscores, punctuation — 'power bi' == 'powerbi'."""
    s = (text or "").lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def norm_text(s: str) -> str:
    """lowercase, non-alphanumerics -> space, collapse. 'schema_metadata' -> 'schema metadata'."""
    return " ".join(re.sub(r"[^0-9a-z]+", " ", (s or "").lower()).split())


def phrase_in(q_norm: str, phrase: str) -> bool:
    p = norm_text(phrase)
    return bool(p) and f" {p} " in f" {q_norm} "


def singular(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w

"""HTML/XSS sanitization for Streamlit-visible strings."""
from __future__ import annotations

import html
import re


_DANGEROUS_TAG_RE = re.compile(
    r"<(?:/?)\s*(?:script|iframe|object|embed|link|meta|style|svg)\b[^>]*>",
    re.I,
)


def escape_html(text: str | None) -> str:
    """Escape HTML special characters (defense-in-depth for unsafe_allow_html)."""
    return html.escape("" if text is None else str(text), quote=True)


def strip_dangerous_html(text: str | None) -> str:
    """Remove high-risk tags without double-escaping already-safe markdown."""
    return _DANGEROUS_TAG_RE.sub("", "" if text is None else str(text))


def sanitize_user_visible(text: str | None) -> str:
    """
    Sanitize user / LLM text for Streamlit markdown.
    Strips high-risk tags then escapes remaining HTML specials.
    """
    return html.escape(strip_dangerous_html(text), quote=False)

"""Request bodies on Nova's local servers: a Content-Length that isn't a number is refused, never a crash."""

from __future__ import annotations

from typing import Any


def body_length(headers: Any) -> int:
    """The declared body size, or -1 when the header is missing a number (callers refuse anything not in 1..limit)."""
    try:
        return int(headers.get("Content-Length") or 0)
    except (TypeError, ValueError):
        return -1

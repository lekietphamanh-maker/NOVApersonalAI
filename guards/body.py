"""Request bodies on Nova's local servers: a Content-Length that isn't a number is refused, never a crash, and a
body is always read before the reply."""

from __future__ import annotations

from typing import Any


def body_length(headers: Any) -> int:
    """The declared body size, or -1 when the header is missing a number (callers refuse anything not in 1..limit)."""
    try:
        return int(headers.get("Content-Length") or 0)
    except (TypeError, ValueError):
        return -1


DRAIN_LIMIT = 32_000_000  # past this a sender is abusive: the reply goes out and the connection may be reset
_CHUNK = 65_536


def read_body(rfile: Any, headers: Any, keep: int) -> bytes | None:
    """Read the declared body before any reply, refusals included: a connection closed with bytes still unread
    is reset by the OS, and the client (on Windows: WinError 10053) loses the answer. The body is returned when
    its size is 1..keep; anything else is read and dropped, and None is returned."""
    length = body_length(headers)
    wanted = 0 < length <= keep
    kept = bytearray()
    remaining = min(length, DRAIN_LIMIT)
    while remaining > 0:
        chunk = rfile.read(min(remaining, _CHUNK))
        if not chunk:
            break
        if wanted:
            kept += chunk
        remaining -= len(chunk)
    return bytes(kept) if wanted and len(kept) == length else None

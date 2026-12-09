"""Screen allow-list: the apps Nova may drive on autopilot without asking. An empty list means every app."""

from __future__ import annotations

import re

MAX_APPS = 20
_WINDOW = re.compile(r'\bin "([^"\n]+)"\s*$')


def allowed_apps(text: object) -> list[str]:
    """The owner's list, from a comma- or line-separated string: trimmed, no repeats, at most MAX_APPS."""
    names = re.split(r"[,\n]", str(text or ""))
    kept: list[str] = []
    for name in (" ".join(name.split())[:60] for name in names):
        if name and name.casefold() not in (seen.casefold() for seen in kept):
            kept.append(name)
    return kept[:MAX_APPS]


def outside_allowed(summary: str, allowed: list[str]) -> bool:
    """True when there is a list and this step's window (the `in "…"` at the end of its first line) isn't on it.
    A step whose window can't be told (opening an app) is matched on its whole first line."""
    if not allowed:
        return False
    first_line = (summary or "").splitlines()[0] if summary else ""
    window = _WINDOW.search(first_line)
    where = (window.group(1) if window else first_line).casefold()
    return not any(app.casefold() in where for app in allowed)

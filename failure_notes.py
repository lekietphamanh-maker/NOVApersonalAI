"""Failure notes: a short line each time a turn seems to have let the owner down, for NOSA's finder to work on.

Only the note is kept: when, why, and the request cut to REQUEST_CHARS characters (redacted like the log). Never the
conversation, never Nova's answer, and nothing at all from a private chat. The owner agreed to this on 2026-12-14.

A turn counts as a failure when:
- the owner's next message says it was wrong ("that's wrong", "no, I said", "it didn't work"),
- the owner asks the same thing again straight away,
- Nova's own answer says she couldn't do it ("I can't", "I couldn't", "something went wrong").
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from guards.redact import redact

FILE = "failure_notes.jsonl"
REQUEST_CHARS = 80
KEPT = 500
CORRECTION = re.compile(r"^(no[,.!]|nope|wrong|that'?s (wrong|not)|not what i|you didn'?t|it didn'?t|didn'?t work|"
                        r"doesn'?t work|that'?s incorrect|i said\b)", re.IGNORECASE)
COULD_NOT = re.compile(r"\b(i can(?:no|')t|i couldn'?t|i'm (?:not able|unable)|i was(?:n'?t| not) able|"
                       r"something went wrong|failed to)\b", re.IGNORECASE)


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.lower()).strip()


def reasons(previous: str, prompt: str, reply: str) -> list[tuple[str, str]]:
    """(request, why) for each failure this turn shows; previous is the owner's message before this one."""
    found: list[tuple[str, str]] = []
    if previous and CORRECTION.search(prompt.strip()):
        found.append((previous, "the owner said it was wrong"))
    elif previous and _plain(previous) and _plain(previous) == _plain(prompt):
        found.append((previous, "the owner had to ask again"))
    if COULD_NOT.search(reply[:400]):
        found.append((prompt, "Nova said she couldn't do it"))
    return found


def note(folder: Path, request: str, why: str, now: datetime | None = None) -> None:
    path = folder / FILE
    line = json.dumps({"at": (now or datetime.now()).isoformat(timespec="minutes"), "why": why,
                       "request": redact(" ".join(request.split()))[:REQUEST_CHARS]})
    try:
        old = path.read_text(encoding="utf-8").splitlines()[-(KEPT - 1):] if path.exists() else []
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([*old, line]) + "\n", encoding="utf-8")
    except OSError:
        pass  # a lost note never breaks a turn


def read(folder: Path) -> list[dict[str, str]]:
    try:
        lines = (folder / FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    notes = []
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get("request"):
            notes.append({key: str(item.get(key, "")) for key in ("at", "why", "request")})
    return notes

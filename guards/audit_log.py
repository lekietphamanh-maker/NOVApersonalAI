"""Approval ledger: one JSON line per ask and answer, each line carrying the hash of the line before it.

Editing, removing or reordering a past line breaks the chain from that line on, and `verify` names where. It is
tamper-evident, not tamper-proof: someone who rewrites the whole file can forge a new chain, so it records what Nova
asked and what the owner answered, it doesn't lock anything.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

from guards.redact import redact

START = "0" * 64


def _digest(entry: dict[str, Any]) -> str:
    body = {key: value for key, value in entry.items() if key != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._last = self._tail_hash()

    def _lines(self) -> list[str]:
        try:
            return self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []

    def _tail_hash(self) -> str:
        for line in reversed(self._lines()):
            try:
                return str(json.loads(line)["hash"])
            except (ValueError, KeyError, TypeError):
                continue
        return START

    def write(self, event: str, **fields: Any) -> dict[str, Any]:
        """Appends one line. Text fields are redacted first, so a key in a summary never lands on disk."""
        clean = {key: redact(value)[:300] if isinstance(value, str) else value for key, value in fields.items()}
        with self._lock:
            entry = {"at": round(time.time(), 3), "event": event, **clean, "prev": self._last}
            entry["hash"] = _digest(entry)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as ledger:
                ledger.write(json.dumps(entry, separators=(",", ":")) + "\n")
            self._last = entry["hash"]
        return entry

    def entries(self) -> list[dict[str, Any]]:
        found = []
        for line in self._lines():
            try:
                found.append(json.loads(line))
            except ValueError:
                found.append({})
        return found

    def verify(self) -> int | None:
        """The number of the first line that doesn't follow from the one before it, or None when the chain holds."""
        previous = START
        for number, entry in enumerate(self.entries()):
            if entry.get("prev") != previous or entry.get("hash") != _digest(entry):
                return number
            previous = entry["hash"]
        return None

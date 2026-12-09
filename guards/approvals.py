"""One approval queue for every place Nova asks the owner: the PC (voice, keys, pop-up), Nova Lite and Telegram.

Each question is a ticket. Only an owner's hand can answer it: a spoken or typed yes on the PC, the phone, the
Telegram chat. A model, a Roommaster or a tool can't answer any ticket, its own included. Every ask, answer and
refusal goes to the ledger.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

from guards.audit_log import AuditLog

OWNER_HANDS = frozenset({"voice", "key", "popup", "phone", "telegram", "terminal"})


class ApprovalQueue:
    def __init__(self, ledger: AuditLog | None = None) -> None:
        self.ledger = ledger
        self._lock = threading.Lock()
        self._open: dict[str, dict[str, Any]] = {}

    def _write(self, event: str, ticket: dict[str, Any], **extra: Any) -> None:
        if self.ledger is not None:
            self.ledger.write(event, ticket=ticket["id"], tool=ticket["name"], summary=ticket["summary"],
                              channel=ticket["channel"], **extra)

    def open(self, name: str, summary: str, channel: str) -> dict[str, Any]:
        ticket = {"id": uuid.uuid4().hex, "name": name, "summary": str(summary)[:2000], "channel": channel,
                  "event": threading.Event(), "approved": False, "by": "", "at": time.time()}
        with self._lock:
            self._open[ticket["id"]] = ticket
        self._write("asked", ticket)
        return ticket

    def first(self, channel: str | None = None) -> dict[str, Any] | None:
        """The oldest question still waiting (on one channel, or anywhere)."""
        with self._lock:
            waiting = [ticket for ticket in self._open.values() if channel in (None, ticket["channel"])]
        return min(waiting, key=lambda ticket: ticket["at"], default=None)

    def answer(self, ticket_id: str, yes: bool, by: str) -> bool:
        with self._lock:
            ticket = self._open.get(str(ticket_id))
            if ticket is None or ticket["event"].is_set():
                return False
            if by not in OWNER_HANDS:
                refused = ticket
            else:
                refused = None
                ticket.update(approved=bool(yes), by=by)
                ticket["event"].set()
        if refused is not None:
            self._write("refused", refused, by=by, why="only the owner answers")
        return refused is None

    def close(self, ticket: dict[str, Any]) -> bool:
        """Ends the question and returns the owner's answer; no answer counts as no."""
        with self._lock:
            self._open.pop(ticket["id"], None)
        outcome = ("approved" if ticket["approved"] else "declined") if ticket["event"].is_set() else "no answer"
        self._write(outcome, ticket, by=ticket["by"])
        return bool(ticket["approved"]) and ticket["event"].is_set()

    def release_all(self) -> None:
        """Nova is closing: every waiting question ends as no."""
        with self._lock:
            waiting = list(self._open.values())
        for ticket in waiting:
            ticket["event"].set()

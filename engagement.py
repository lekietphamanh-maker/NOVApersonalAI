"""Rules of engagement for anything Nova attacks off this PC (Shannon, BugHunter's active commands): the owner signs
a scope, a time window and the actions that are off limits before a run, and every run is checked against them.
The idea is Decepticon's RoE gate (github.com/BitterSecurity/Decepticon, Apache-2.0); this is Nova's own code.

An engagement covers a target when the target's host is in its scope (an exact host, "*.example.com" for its
subdomains, or a network like 192.168.1.0/24), the clock is inside its window and the action isn't forbidden.
The owner's own PC needs no engagement. Signed engagements are kept, expired ones too, as the record of what was
allowed when.
"""
from __future__ import annotations

import ipaddress
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from atomic_file import atomic_write

ACTIONS = {"recon": "map and fingerprint the target", "hunt": "an active BugHunter hunt",
           "exploit": "prove a hole by attacking it (Shannon)"}
THIS_PC = {"localhost", "host.docker.internal", "::1"}
SIGNED_HOURS = 8
NEVER = ("denial of service", "changing or deleting real data (use a test copy)", "anything outside the scope")


def host_of(target: str) -> str:
    """The host of an address or URL, lowercased: "http://192.168.1.5:3000/x" gives "192.168.1.5"."""
    text = " ".join(str(target).split())
    return (urlsplit(text if "://" in text else f"//{text}").hostname or "").lower()


def on_this_pc(host: str) -> bool:
    """Only a loopback address or one of THIS_PC's names: "127.example.com" is a domain anywhere on the internet."""
    try:
        return host in THIS_PC or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _in_scope(host: str, entry: str) -> bool:
    entry = entry.strip().lower()
    if entry.startswith("*."):
        return host.endswith(entry[1:])
    if "/" in entry:
        try:
            return ipaddress.ip_address(host) in ipaddress.ip_network(entry, strict=False)
        except ValueError:
            return False
    return host == entry


@dataclass(frozen=True)
class Engagement:
    scope: tuple[str, ...]
    starts: str  # ISO times, local clock
    ends: str
    forbidden: tuple[str, ...]
    signed_at: str

    def covers(self, host: str, now: datetime) -> bool:
        inside = datetime.fromisoformat(self.starts) <= now <= datetime.fromisoformat(self.ends)
        return inside and any(_in_scope(host, entry) for entry in self.scope)


class Engagements:
    """The signed engagements, in one JSON file."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def all(self) -> list[Engagement]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [Engagement(tuple(row["scope"]), row["starts"], row["ends"], tuple(row["forbidden"]), row["signed_at"])
                for row in rows if isinstance(row, dict) and {"scope", "starts", "ends", "forbidden", "signed_at"} <= set(row)]

    def sign(self, scope: list[str], hours: float = SIGNED_HOURS, forbidden: tuple[str, ...] = (),
             now: datetime | None = None) -> Engagement:
        """Record the owner's signature on these rules, in effect from now for `hours`."""
        unknown = set(forbidden) - set(ACTIONS)
        if unknown or not [entry for entry in scope if entry.strip()]:
            raise ValueError("an engagement needs at least one target in scope and only known actions forbidden")
        start = (now or datetime.now()).replace(microsecond=0)
        engagement = Engagement(tuple(entry.strip().lower() for entry in scope if entry.strip()), start.isoformat(),
                                (start + timedelta(hours=hours)).isoformat(), tuple(forbidden), start.isoformat())
        atomic_write(self.path, json.dumps([asdict(row) for row in self.all() + [engagement]], indent=1))
        return engagement

    def allowing(self, target: str, action: str, now: datetime | None = None) -> Engagement | None:
        """The signed engagement in effect now that allows `action` on `target`, if there is one."""
        host, when = host_of(target), now or datetime.now()
        return next((row for row in self.all() if row.covers(host, when) and action not in row.forbidden), None)

    def problem(self, target: str, action: str, now: datetime | None = None) -> str:
        """Why `action` on `target` isn't allowed right now ("" when it is)."""
        host = host_of(target)
        if not host:
            return "there's no target address to check against the rules of engagement"
        if on_this_pc(host) or self.allowing(target, action, now):
            return ""
        if any(row.covers(host, now or datetime.now()) for row in self.all()):
            return f"the rules of engagement for {host} forbid {ACTIONS.get(action, action)}"
        return f"{host} isn't in a signed engagement that's in effect now: sign the rules of engagement for it first"


def rules_text(target: str, hours: float = SIGNED_HOURS) -> str:
    """What the owner signs, in plain words."""
    return (f"In scope: {host_of(target)} only, for the next {hours:g} hours.\n"
            f"Never: {'; '.join(NEVER)}.\n\n"
            "By signing you confirm this target is yours, or that you have written permission to test it. "
            "The signed rules are kept with Nova's records.")

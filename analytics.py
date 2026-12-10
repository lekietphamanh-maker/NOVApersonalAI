"""Usage analytics to the owner's own PostHog project. Off unless the owner turns it on in Settings.

Two layers decide what may leave, both fail-closed (OpenJarvis's design, Apache-2.0; our own implementation):
1. EVENTS is the allow-list. An event not listed is dropped, and so is any property it doesn't declare.
2. redact() drops a value that looks like an email, IP, MAC, home path, key, token or JWT, or is over 200 characters.
No chat content, prompts, file names or answers are ever an event property. Nothing is sent to OpenJarvis or anyone
but the PostHog project whose key the owner pastes in.
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from nova_log import LOG

MAX_STRING = 200
FLUSH_SECONDS = 30
FLUSH_AT = 20
QUEUE_LIMIT = 500
SEND_TIMEOUT = 10
REFUSED_HOSTS = ("34.231.106.201.sslip.io",)  # OpenJarvis's own collector: never the destination

Validator = Callable[[Any], bool]


def _count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


def _one_of(*allowed: str) -> Validator:
    return lambda value: isinstance(value, str) and value in allowed


def _version(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"\d+\.\d+(\.\d+)?[\w.-]{0,16}", value) is not None


BILLING = _one_of("local", "plan", "free", "api_key", "provider")
EVENTS: dict[str, dict[str, Validator]] = {
    "app_started": {"version": _version, "os": _one_of("windows", "darwin", "linux")},
    "answer_finished": {"billing": BILLING, "latency_ms": _count, "tokens_in": _count, "tokens_out": _count,
                        "cost_usd": _number, "tools": _count},
    "doctor_run": {"failed": _count, "warned": _count},
}

PRIVATE_PATTERNS = tuple(re.compile(pattern) for pattern in (
    r"[\w.+-]+@[\w-]+\.[\w.-]+",                       # email
    r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",         # IPv4
    r"\b(?:[0-9A-Fa-f]{1,4}:){2,}[0-9A-Fa-f]{0,4}\b",  # IPv6
    r"\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b",       # MAC
    r"(?i)/Users/[^/\s]+|/home/[^/\s]+|[A-Z]:\\Users\\|\$HOME|~/|file://",  # home paths
    r"\b(?:sk|xox[bp])-[A-Za-z0-9_-]{8,}|\bgh[po]_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{20,}",  # keys
    r"\bya29\.[0-9A-Za-z_-]+|(?i:\bbearer\s+[A-Za-z0-9._-]+)",                # tokens
    r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",                     # JWT
    r"(?i)\b(?:password|secret|api_key|token)\s*[:=]\s*\S+",
    r"\b[A-Za-z0-9-]+\.local\b",                                                 # a named machine
))


def looks_private(text: str) -> bool:
    return any(pattern.search(text) for pattern in PRIVATE_PATTERNS)


def redact(properties: dict[str, Any]) -> dict[str, Any]:
    """Keeps plain numbers, booleans and short strings that look like nothing personal. Lists and objects never go."""
    kept: dict[str, Any] = {}
    for name, value in properties.items():
        if isinstance(value, str):
            if not value or len(value) > MAX_STRING or looks_private(value):
                continue
        elif value is not None and not isinstance(value, (bool, int, float)):
            continue
        if value is not None:
            kept[name] = value
    return kept


def allowed(event: str, properties: dict[str, Any]) -> dict[str, Any] | None:
    """The event's declared properties that pass their check, or None for an event that isn't on the list."""
    spec = EVENTS.get(event)
    if spec is None:
        return None
    return {name: value for name, value in properties.items() if name in spec and spec[name](value)}


def destination_problem(host: str, key: str) -> str | None:
    """Why this project can't be used, or None. HTTPS only (plain HTTP just for a PostHog on this PC)."""
    if not re.fullmatch(r"phc_[A-Za-z0-9_-]{10,}", key or ""):
        return "Paste your PostHog project key (it starts with phc_)."
    parts = urlsplit(host or "")
    if not parts.hostname:
        return "Paste your PostHog address, e.g. https://us.i.posthog.com."
    if parts.hostname in REFUSED_HOSTS:
        return "That is OpenJarvis's collector, not your own project."
    if parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")):
        return None
    return "Use an https:// address (plain http only for a PostHog running on this PC)."


class Analytics:
    """Queues allowed events and sends them in batches from a background thread. Never raises into Nova."""

    def __init__(self, opener: Callable[..., Any] = urlopen) -> None:
        self.opener = opener
        self._lock = threading.Lock()
        self._queue: list[dict[str, Any]] = []
        self._host = self._key = self._id = ""
        self._timer: threading.Timer | None = None

    @property
    def enabled(self) -> bool:
        return bool(self._key)

    def configure(self, enabled: bool, host: str, key: str, anonymous_id: str) -> None:
        """Turns sending on for a valid project, or off (dropping anything queued)."""
        with self._lock:
            if not enabled or destination_problem(host, key) is not None:
                self._host = self._key = self._id = ""
                self._queue.clear()
                return
            self._host, self._key, self._id = host.rstrip("/"), key, anonymous_id or uuid.uuid4().hex

    def capture(self, event: str, properties: dict[str, Any] | None = None) -> None:
        if not self.enabled:
            return
        cleaned = allowed(event, redact(properties or {}))
        if cleaned is None:
            LOG.debug("analytics event not on the list, dropped: %s", event)
            return
        with self._lock:
            if len(self._queue) >= QUEUE_LIMIT:
                return
            self._queue.append({"event": event, "distinct_id": self._id, "properties": cleaned,
                                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            full = len(self._queue) >= FLUSH_AT
            if self._timer is None and not full:
                self._timer = threading.Timer(FLUSH_SECONDS, self.flush)
                self._timer.daemon = True
                self._timer.start()
        if full:
            threading.Thread(target=self.flush, name="NovaAnalytics", daemon=True).start()

    def flush(self) -> None:
        with self._lock:
            batch, self._queue = self._queue, []
            host, key = self._host, self._key
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        if not batch or not key:
            return
        body = json.dumps({"api_key": key, "batch": batch}).encode("utf-8")
        try:
            with self.opener(Request(f"{host}/batch/", data=body, headers={"Content-Type": "application/json"},
                                     method="POST"), timeout=SEND_TIMEOUT):
                pass
        except Exception as exc:  # analytics never gets in the way: the batch is dropped, not retried
            LOG.debug("analytics batch not sent: %s", exc)

"""Secrets kept out of logs, the request log and anything sent to an online brain.

The patterns start from OpenJarvis security/credential_stripper.py and taint.py (Apache-2.0) and add the keys Nova
itself holds: Anthropic, Google, Telegram bot tokens and fine-grained GitHub tokens.
"""
from __future__ import annotations

import re

_SECRETS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("anthropic_key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("api_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("google_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b")),
    ("github_token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("slack_token", re.compile(r"\bxox[abpr]-[0-9A-Za-z-]{10,}")),
    ("telegram_token", re.compile(r"(?<!\d)\d{8,10}:[A-Za-z0-9_-]{30,}")),  # also glued to /bot in an API address
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-.=]{20,}")),
    ("secret", re.compile(r"(?i)\b(?:password|passwd|secret|token|api[_-]?key)\s*[=:]\s*\S{8,}")),
)


def redact(text: str) -> str:
    """The text with every secret-looking run replaced by [REDACTED:kind]."""
    for kind, pattern in _SECRETS:
        text = pattern.sub(f"[REDACTED:{kind}]", text)
    return text


def secret_kinds(text: str) -> list[str]:
    """Which kinds of secret the text holds, if any (for a block message; the secret itself is never repeated)."""
    return sorted({kind for kind, pattern in _SECRETS if pattern.search(text)})

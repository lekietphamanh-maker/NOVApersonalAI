"""Nova's log: one rotating file (nova.log, MAX_BYTES × BACKUPS) in the data folder. Every line, tracebacks included,
goes through the redactor first, so a key a tool read never lands in it. Until start() runs, nothing is written."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from guards.redact import redact

LOG = logging.getLogger("nova")
LOG.addHandler(logging.NullHandler())
MAX_BYTES = 1_000_000
BACKUPS = 3


class _Redacted(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = redact(record.getMessage()), None
        if record.exc_info:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
            record.exc_info = None
        return True


def start(folder: Path) -> Path:
    """Writes the log into folder/nova.log from now on (once per run). Returns the file."""
    path = folder / "nova.log"
    if any(isinstance(handler, RotatingFileHandler) for handler in LOG.handlers):
        return path
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8", delay=True)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    handler.addFilter(_Redacted())
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    return path

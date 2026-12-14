"""Every change to Nova and every failure, as one timeline for the Changes tab in Memo's Library.

Read-only. It gathers what NOSA already writes down:

- <vault>/auto/ledger.json: changes auto mode put in (watching, kept, rolled back, stuck)
- <vault>/auto/changelog.md and <vault>/selfcoding/changelog.md: every attempt, including the rejected ones
- <vault>/auto/alerts.md: what NOSA told your phone
- <vault>/auto/shannon_due.json: changes that want a Shannon check
- <vault>/auto/iwt/: what you checked in Faba's IWT, and whether you sent it to self update
- failure_notes.jsonl in the data folder: requests Nova got wrong
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import failure_notes
import iwt
import nosa_auto

ITEMS_SHOWN = 300
CHANGELOG_LINE = re.compile(r"^- (\d{4}-\d\d-\d\d \d\d:\d\d) \*\*(.+?)\*\* (.+?) \((\w+)\)(?: -> (\S+))?$")
ALERT_LINE = re.compile(r"^- (\d{4}-\d\d-\d\d \d\d:\d\d) (.+)$")
FAILED = ("reject", "couldn't", "fail")


def _iso(stamp: str) -> str:
    return stamp.replace(" ", "T")


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def ledger_items(vault: Path) -> list[dict[str, Any]]:
    return [{"at": entry.applied_at, "kind": entry.state, "group": "failure" if entry.state in
             (nosa_auto.ROLLED_BACK, nosa_auto.STUCK) else "change", "title": entry.title,
             "detail": "; ".join(part for part in (entry.note, ", ".join(entry.files[:6])) if part)}
            for entry in nosa_auto.AutoLedger(vault).entries()]


def changelog_items(path: Path, mode: str) -> list[dict[str, Any]]:
    items = []
    for line in _lines(path):
        found = CHANGELOG_LINE.match(line.strip())
        if not found:
            continue
        stamp, outcome, title, source, proposal = found.groups()
        if outcome.startswith("added"):
            continue  # the ledger has it, with what happened after
        failed = any(word in outcome for word in FAILED)
        items.append({"at": _iso(stamp), "kind": "rejected" if failed else "proposal", "title": title,
                      "group": "failure" if failed else "change",
                      "detail": f"{mode}, from {source}: {outcome}" + (f" ({proposal})" if proposal else "")})
    return items


def alert_items(vault: Path) -> list[dict[str, Any]]:
    items = []
    for line in _lines(vault / nosa_auto.FOLDER / "alerts.md"):
        found = ALERT_LINE.match(line.strip())
        if found:
            items.append({"at": _iso(found.group(1)), "kind": "alert", "group": "alert", "title": found.group(2),
                          "detail": "sent to your phone"})
    return items


def shannon_items(vault: Path) -> list[dict[str, Any]]:
    try:
        due = json.loads((vault / "auto" / "shannon_due.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [{"at": str(item.get("at", "")), "kind": "shannon due", "group": "alert",
             "title": f"Shannon check due: {item.get('change', '')}",
             "detail": "Run Shannon on the live Nova: " + ", ".join(item.get("files", [])[:6])}
            for item in due if isinstance(item, dict)]


def iwt_items(vault: Path) -> list[dict[str, Any]]:
    return [{"at": report.get("at", ""), "kind": "iwt", "group": "change", "title": f"IWT: {report.get('title', '')}",
             "detail": f"{report.get('verdict', '')}: {report.get('why', '')}"
                       + (" Sent to self update." if report.get("queued") else "")}
            for report in iwt.reports(vault, limit=ITEMS_SHOWN)]


def failure_items(data_dir: Path) -> list[dict[str, Any]]:
    return [{"at": note.get("at", ""), "kind": "failed request", "group": "failure", "title": note.get("request", ""),
             "detail": note.get("why", "")} for note in failure_notes.read(data_dir)]


def timeline(vault: Path, data_dir: Path) -> dict[str, Any]:
    items = [*ledger_items(vault), *changelog_items(vault / nosa_auto.FOLDER / "changelog.md", "auto mode"),
             *changelog_items(vault / "selfcoding" / "changelog.md", "proposal mode"), *alert_items(vault),
             *shannon_items(vault), *iwt_items(vault), *failure_items(data_dir)]
    items.sort(key=lambda item: item["at"], reverse=True)
    counts: dict[str, int] = {}
    for item in items:
        counts[item["group"]] = counts.get(item["group"], 0) + 1
    return {"paused": nosa_auto.paused(vault), "vault": str(vault), "counts": counts,
            "watching": len(nosa_auto.AutoLedger(vault).watching()), "items": items[:ITEMS_SHOWN]}

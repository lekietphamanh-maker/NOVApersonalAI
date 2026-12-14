"""NOSA's finder for auto mode: what to improve, from Nova's own signals and from sources that can't set the agenda.

- **Failure notes** (failure_notes.py, in the live Nova's data folder): requests that went wrong, the most frequent
  first. The task says what went wrong; finding the cause is the writer's job.
- **Security advisories** (OSV.dev, for the exact versions requirements.txt pins): a task to move a pin to the first
  version that fixes them. The advisory text itself never reaches the writer: only the package, the versions and
  the advisory ids.
- **IWT** (I Want This, Faba): what the owner pasted and sent to self-update, in <vault>/auto/iwt_queue.json, with
  its source (repository, pinned commit, license) for the license gate.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import failure_notes
from atomic_file import atomic_write
from nosa_license import Source
from nosa_selfcode import Task, task_id

FAILURES_PER_RUN = 2
OSV_BATCH = "https://api.osv.dev/v1/querybatch"
OSV_VULN = "https://api.osv.dev/v1/vulns/"
PIN = re.compile(r"^([A-Za-z0-9_.\-]+)==([A-Za-z0-9_.!+\-]+)\s*(;.*)?$")
IWT_QUEUE = "auto/iwt_queue.json"
SHARED_IWT = Path(".nova") / "iwt"  # in the folder the two PCs sync; each PC writes only <pc>.json

Fetch = Callable[[str, dict | None], dict]  # (url, json body or None for GET) -> parsed JSON


@dataclass(frozen=True)
class Work:
    task: Task
    source: Source | None = None


def failure_tasks(data_dir: Path, limit: int = FAILURES_PER_RUN) -> list[Work]:
    notes = failure_notes.read(data_dir)
    counted = Counter((note["request"], note["why"]) for note in notes)
    tasks = []
    for (request, why), times in counted.most_common(limit):
        detail = (f"Nova let the owner down on this request {times} time(s) ({why}): \"{request}\". Find the cause "
                  "in Nova's code (the tool it should have used, how the request is understood, or how the answer is "
                  "made) and fix it. If nothing in the code is at fault, change nothing and say why.")
        tasks.append(Work(Task(task_id("failure", f"{request}|{why}"), "failure", f"Failed: {request}"[:80], detail)))
    return tasks


def pins(requirements: str) -> list[tuple[str, str]]:
    found = []
    for line in requirements.splitlines():
        match = PIN.match(line.split("#")[0].strip())
        if match:
            found.append((match.group(1), match.group(2)))
    return found


def _version_key(version: str) -> tuple:
    return tuple(int(part) if part.isdigit() else part for part in re.split(r"[.\-+!]", version))


def first_fix(vulnerability: dict, package: str, current: str) -> str:
    """The lowest 'fixed' version above `current` that the advisory names for this PyPI package ("" when none)."""
    fixes = []
    for affected in vulnerability.get("affected") or []:
        info = affected.get("package") or {}
        if info.get("ecosystem") != "PyPI" or str(info.get("name", "")).lower() != package.lower():
            continue
        for range_ in affected.get("ranges") or []:
            fixes += [event["fixed"] for event in range_.get("events") or [] if "fixed" in event]
    later = [fix for fix in fixes if _version_key(fix) > _version_key(current)]
    return min(later, key=_version_key) if later else ""


def advisory_tasks(requirements: str, fetch: Fetch) -> list[Work]:
    pinned = pins(requirements)
    if not pinned:
        return []
    queries = [{"package": {"name": name, "ecosystem": "PyPI"}, "version": version} for name, version in pinned]
    results = fetch(OSV_BATCH, {"queries": queries}).get("results") or []
    tasks = []
    for (name, version), result in zip(pinned, results):
        ids = [vuln["id"] for vuln in (result or {}).get("vulns") or [] if vuln.get("id")]
        if not ids:
            continue
        fix = max((first_fix(fetch(OSV_VULN + vuln_id, None), name, version) for vuln_id in ids[:5]),
                  key=lambda value: _version_key(value) if value else (), default="")
        if not fix:
            continue
        detail = (f"requirements.txt pins {name}=={version}, which has known security advisories ({', '.join(ids[:5])}). "
                  f"Change that pin to {name}=={fix}, keeping the line's platform marker and comment, and adjust any "
                  "code that breaks with the new version. Change nothing else.")
        tasks.append(Work(Task(task_id("advisory", f"{name}=={version}"), "advisory",
                               f"Security update: {name} {version} -> {fix}", detail)))
    return tasks


def shared_folder(data_dir: Path) -> Path | None:
    """The folder this PC shares with the owner's other PC (Settings → Share with my other PC), None when off."""
    try:
        settings = json.loads((data_dir / "alfred_settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(settings, dict) or not settings.get("share_pcs"):
        return None
    return Path(settings.get("second_brain_vault") or Path.home() / "Documents" / "Second Brain")


def _entries(path: Path) -> list:
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return entries if isinstance(entries, list) else []


def iwt_work(vault: Path, shared: Path | None = None) -> list[Work]:
    """IWT requests from this PC's queue and, with a shared folder, the ones the other PC sent through it."""
    entries = _entries(vault / IWT_QUEUE)
    if shared is not None:
        for sent in sorted((shared / SHARED_IWT).glob("*.json")):
            entries += _entries(sent)
    work, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id") or not entry.get("detail") or entry["id"] in seen:
            continue
        seen.add(entry["id"])
        raw = entry.get("source") or None
        source = Source(str(raw["url"]), str(raw.get("commit", "")), str(raw.get("spdx", ""))) \
            if isinstance(raw, dict) and raw.get("url") else None
        task = Task(str(entry["id"]), "iwt", str(entry.get("title", ""))[:80], str(entry["detail"]))
        work.append(Work(task, source))
    return work


def _add_once(path: Path, entry: dict) -> None:
    entries = _entries(path)
    if any(isinstance(item, dict) and item.get("id") == entry["id"] for item in entries):
        return
    atomic_write(path, json.dumps([*entries, entry], indent=1))


def queue_iwt(vault: Path, entry: dict) -> None:
    """Adds one IWT request to this PC's queue (Faba's "Enter self update"), once per id."""
    _add_once(vault / IWT_QUEUE, entry)


def send_iwt(shared: Path, pc: str, entry: dict) -> None:
    """Sends one IWT request to the other PC's auto mode through the shared folder, in this PC's own file."""
    _add_once(shared / SHARED_IWT / f"{pc}.json", entry)

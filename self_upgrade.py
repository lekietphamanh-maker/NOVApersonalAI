"""Self-upgrades, the owner's way: they ask Nova for one change to herself, the workshop PC (the laptop) builds it with
Claude Code and runs every check, and Nova asks before anything goes in. Nothing installs without the owner's yes.

The PCs talk through the shared folder (Settings → Share with my other PC), in .nova/upgrades/. Each PC writes only
its own files:
- requests/<id>.json   Nova on the main PC: the owner's words and the commit she runs on
- ready/<id>.json      the workshop (nosa_upgrade.py): what changed, each check's verdict, the commit to approve
- ready/<id>.bundle    the workshop: that commit, for the main PC to fetch
- answers/<id>.json    Nova on the main PC: install or discard, the exact commit approved, whose hand answered
- installed/<id>.json  the main PC (nosa_upgrade.py install): what went in

Self-coding can't edit this file (nosa_judges.OFF_LIMITS): an upgrade never changes how upgrades are asked for or approved.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from atomic_file import atomic_write
from tool_registry import ToolContext, register

FOLDER = Path(".nova") / "upgrades"
ID = re.compile(r"up-[0-9a-f]{10}")
COMMIT = re.compile(r"[0-9a-f]{40}")
MIN_WORDS = 4
MAX_CHARS = 1000
VAGUE = re.compile(r"\b(whatever you (want|like|think)|anything|everything|surprise me|your choice)\b|"
                   r"^(please )?(make|get) (yourself|nova) (better|smarter|faster|good)[.!]*$|"
                   r"^(please )?(improve|upgrade|update|fix|change) (yourself|nova|your code)[.!]*$", re.IGNORECASE)
TOLD_KEPT = 200

SELF_UPGRADE_TOOL: dict[str, Any] = {"type": "function", "function": {
    "name": "self_upgrade",
    "description": "Ask for one small, specific change to Nova herself (a feature or a fix in her own code) that the "
                   "owner asked for in this message. Claude Code builds it on the owner's workshop PC and every check "
                   "runs there; nothing goes in until the owner says install. Only when the owner asked for a change "
                   "to Nova, never on your own idea; for the owner's own projects use build.",
    "parameters": {"type": "object", "properties": {"change": {
        "type": "string", "description": "The change in the owner's own words, with every detail they gave."}},
        "required": ["change"], "additionalProperties": False}}}


def upgrade_id(words: str, at: str) -> str:
    return "up-" + hashlib.sha256(f"{at}:{words}".encode("utf-8")).hexdigest()[:10]


def vague_reason(words: str) -> str:
    """Why these words can't become an upgrade, or "" when they can."""
    if len(words.split()) < MIN_WORDS:
        return "that's too short to build from."
    if len(words) > MAX_CHARS:
        return "that's more than one small change; split it into separate requests."
    if VAGUE.search(words):
        return "it doesn't say what to change."
    return ""


def live_commit(folder: Path) -> str:
    """The commit Nova runs on, or "" when she doesn't run from a git checkout (the installed build)."""
    if not (folder / ".git").exists():
        return ""
    quiet = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform == "win32" else {}
    try:
        done = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=15, **quiet)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    commit = done.stdout.strip()
    return commit if done.returncode == 0 and COMMIT.fullmatch(commit) else ""


def file_for(shared: Path, kind: str, upgrade: str, suffix: str = ".json") -> Path:
    return shared / FOLDER / kind / f"{upgrade}{suffix}"


def read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def every(shared: Path, kind: str) -> list[dict[str, Any]]:
    """Every readable <kind>/<id>.json whose id matches its name, oldest first."""
    found = []
    for path in (shared / FOLDER / kind).glob("up-*.json"):
        data = read(path) if ID.fullmatch(path.stem) else None
        if data is not None and data.get("id") == path.stem:
            found.append(data)
    return sorted(found, key=lambda data: (str(data.get("at", "")), data["id"]))


def request(shared: Path, pc: str, words: str, base: str, now: datetime | None = None) -> dict[str, Any]:
    at = (now or datetime.now()).isoformat(timespec="seconds")
    entry = {"id": upgrade_id(words, at), "words": words, "base": base, "pc": pc, "at": at}
    atomic_write(file_for(shared, "requests", entry["id"]), json.dumps(entry, indent=1))
    return entry


def outcomes(shared: Path, pc: str) -> list[dict[str, Any]]:
    """The workshop's reports on what this PC asked for, oldest first."""
    mine = {entry["id"] for entry in every(shared, "requests") if entry.get("pc") == pc}
    return [report for report in every(shared, "ready") if report["id"] in mine]


def waiting(shared: Path, pc: str) -> list[dict[str, Any]]:
    """Upgrades this PC asked for that passed every check and have no answer yet, oldest first."""
    return [report for report in outcomes(shared, pc) if report.get("passed") and COMMIT.fullmatch(str(report.get("commit")))
            and not file_for(shared, "answers", report["id"]).exists()]


def state(shared: Path, upgrade: str) -> str:
    """Where one upgrade is, in a few words."""
    if file_for(shared, "installed", upgrade).exists():
        return "installed"
    answer = read(file_for(shared, "answers", upgrade))
    if answer is not None:
        return "approved, not installed yet" if answer.get("install") is True else "discarded"
    report = read(file_for(shared, "ready", upgrade))
    if report is None:
        return "waiting for the workshop"
    return "ready for your answer" if report.get("passed") else "didn't pass"


def record_answer(shared: Path, pc: str, report: dict[str, Any], install: bool, by: str,
                  now: datetime | None = None) -> dict[str, Any]:
    """The owner's answer, tied to the exact commit they were shown: install takes only that commit."""
    answer = {"id": report["id"], "install": bool(install), "commit": report["commit"], "base": report["base"],
              "by": by, "pc": pc, "at": (now or datetime.now()).isoformat(timespec="seconds")}
    atomic_write(file_for(shared, "answers", report["id"]), json.dumps(answer, indent=1))
    return answer


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def changed_line(report: dict[str, Any]) -> str:
    files = [item for item in report.get("files") or [] if isinstance(item, dict)]
    lines = sum(int(item.get("added") or 0) + int(item.get("removed") or 0) for item in files)
    names = ", ".join(str(item.get("path")) for item in files[:4]) + (f" and {len(files) - 4} more" if len(files) > 4 else "")
    return f"{_plural(len(files), 'file')}, {_plural(lines, 'line')}: {names}"


def question(report: dict[str, Any]) -> str:
    checks = ", ".join(str(verdict.get("check")) for verdict in report.get("verdicts") or [] if verdict.get("passed"))
    said = " ".join(str(report.get("summary") or "").split())[:300]
    return (f"Upgrade ready: {str(report.get('words'))[:160]}. Claude Code changed {changed_line(report)}."
            f"{' ' + said if said else ''} Every check passed ({checks}). Install it?")


def failure_line(report: dict[str, Any]) -> str:
    failed = next((verdict for verdict in report.get("verdicts") or [] if verdict.get("passed") is False), None)
    why = report.get("refused") or (f"{failed.get('check')}: {failed.get('said')}" if failed else "nothing changed")
    return f"The upgrade “{str(report.get('words'))[:160]}” didn't pass ({str(why)[:300]}). Nothing changed."


class Told:
    """The workshop reports Nova already told the owner about, kept in the data folder so a restart doesn't repeat
    a failure; a report still waiting for an answer is asked about again after a restart regardless."""

    def __init__(self, path: Path) -> None:
        self.path = path
        data = read(path) or {}
        self.ids: list[str] = [str(item) for item in data.get("told") or [] if ID.fullmatch(str(item))]

    def __contains__(self, upgrade: str) -> bool:
        return upgrade in self.ids

    def add(self, upgrade: str) -> None:
        if upgrade not in self.ids:
            self.ids = [*self.ids, upgrade][-TOLD_KEPT:]
            atomic_write(self.path, json.dumps({"told": self.ids}, indent=1))


def run(_name: str, arguments: dict[str, Any], context: ToolContext) -> str:
    if context.self_upgrade is None:
        return "Self-upgrades aren't set up on this PC."
    words = " ".join(str(arguments.get("change") or "").split())
    why = vague_reason(words)
    if why:
        return f"Not sent: {why} Ask the owner for one specific change to Nova."
    if not context.approve("self_upgrade", {"summary": f"Have Claude Code build this upgrade to Nova on your workshop "
                                                       f"PC (nothing installs until you say so): {words[:200]}"}):
        return "The owner declined; nothing was sent."
    return context.self_upgrade(words)


register([SELF_UPGRADE_TOOL], run)

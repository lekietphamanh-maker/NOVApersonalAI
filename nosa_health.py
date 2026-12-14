"""NOSA's health watch for auto mode: is Nova worse since a change went in?

It reads only what Nova already writes (nova.log and its rotated copies in the data folder) and the network
allow list's refusals (egress.log, nosa_egress.py), and compares the time since the change with the day before it:

- **problems**: ERROR/CRITICAL lines, plus any line followed by a traceback (Nova logs handled failures at INFO
  with the traceback). Worse when there are at least MIN_PROBLEMS since the change and the rate per hour is more
  than double the day before's.
- **a new failure in a changed file**: a traceback since the change that names one of its files, with a message the
  day before didn't have. One is enough.
- **restarts**: Nova writes a doctor report each time it starts. A crash loop shows as many more starts than before.
- **a refused host**: Nova tried to reach a site that isn't on the allow list. One is enough, and auto mode pauses
  too: that's the sign of code doing something nobody asked for.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

RECORD = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (\w+) (.*)$")
MIN_PROBLEMS = 3
RATE_FACTOR = 2.0
MIN_RESTARTS = 4
BASELINE_HOURS = 24
START_MARKER = "doctor"


@dataclass(frozen=True)
class Record:
    when: datetime
    level: str
    message: str
    traceback: str  # "" when none followed

    @property
    def problem(self) -> bool:
        return self.level in ("ERROR", "CRITICAL") or bool(self.traceback)

    def names_file(self, files: list[str]) -> bool:
        return any(re.search(rf"[\\/\"]{re.escape(Path(name).name)}\"", self.traceback) for name in files)


@dataclass(frozen=True)
class Verdict:
    worse: bool
    reason: str
    refused_host: bool = False


def records(text: str) -> list[Record]:
    found: list[Record] = []
    current: tuple[datetime, str, str] | None = None
    extra: list[str] = []

    def close() -> None:
        if current:
            tail = "\n".join(extra)
            found.append(Record(*current, tail if "Traceback (most recent call last)" in tail else ""))

    for line in text.splitlines():
        match = RECORD.match(line)
        if not match:
            extra.append(line)
            continue
        close()
        current, extra = (datetime.fromisoformat(match.group(1)), match.group(2), match.group(3)), []
    close()
    return found


def read_log(data_dir: Path) -> list[Record]:
    """nova.log and its rotated copies, oldest first."""
    paths = sorted(data_dir.glob("nova.log.*"), key=lambda path: path.suffix, reverse=True) + [data_dir / "nova.log"]
    text = []
    for path in paths:
        try:
            text.append(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    return sorted(records("\n".join(text)), key=lambda record: record.when)


def refused_hosts(data_dir: Path, since: datetime) -> list[str]:
    """Hosts the allow list refused since `since` (egress.log lines: '<iso time> refused <host>')."""
    try:
        lines = (data_dir / "egress.log").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    hosts = []
    for line in lines:
        parts = line.split()
        if len(parts) == 3 and parts[1] == "refused":
            try:
                if datetime.fromisoformat(parts[0]) >= since and parts[2] not in hosts:
                    hosts.append(parts[2])
            except ValueError:
                continue
    return hosts


def judge(log: list[Record], refused: list[str], applied: datetime, now: datetime, files: list[str]) -> Verdict:
    if refused:
        return Verdict(True, f"Nova tried to reach {', '.join(refused[:3])}, which isn't on the allow list", True)
    before = [r for r in log if applied - timedelta(hours=BASELINE_HOURS) <= r.when < applied]
    after = [r for r in log if applied <= r.when <= now]
    hours = max((now - applied).total_seconds() / 3600, 1.0)
    old_messages = {r.message for r in before if r.problem}
    for record in after:
        if record.problem and record.message not in old_messages and record.names_file(files):
            return Verdict(True, f"new failure in a changed file: {record.message[:120]}")
    problems_before = sum(r.problem for r in before) / BASELINE_HOURS
    problems_after = sum(r.problem for r in after)
    if problems_after >= MIN_PROBLEMS and problems_after / hours > RATE_FACTOR * problems_before:
        return Verdict(True, f"{problems_after} problems in {hours:.0f} h since the change, against "
                             f"{problems_before * hours:.1f} expected from the day before")
    starts_before = sum(r.message.startswith(START_MARKER) for r in before) / BASELINE_HOURS
    starts_after = sum(r.message.startswith(START_MARKER) for r in after)
    if starts_after >= MIN_RESTARTS and starts_after / hours > RATE_FACTOR * starts_before:
        return Verdict(True, f"Nova started {starts_after} times in {hours:.0f} h since the change (a crash loop?)")
    return Verdict(False, f"{problems_after} problems, {starts_after} starts in {hours:.0f} h: no worse than before")


def check(data_dir: Path, applied: datetime, now: datetime, files: list[str]) -> Verdict:
    return judge(read_log(data_dir), refused_hosts(data_dir, applied), applied, now, files)

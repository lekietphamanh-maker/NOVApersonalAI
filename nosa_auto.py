"""NOSA auto mode: a change that passed every gate goes into the live Nova by itself, and comes out again by itself
if Nova gets worse.

Two checkouts on the laptop, never one:
- the NOSA checkout (the one you pull): NOSA, its judges and the writer's limits run from here. Auto mode never
  changes it, so a change can't loosen the checks that judged it.
- the live checkout (Nova runs from it with run.bat): auto mode's changes go here, as fast-forwards of the
  `nova-fix/...` branch self-coding made from the live HEAD. Every change is one commit, so a rollback is `git revert`
  of exactly that change, kept in history.

Before each change: a backup of Nova's data folder in <vault>/auto/backups (kept 10). Rollback puts the code back
only. The data is never restored by itself, because that would erase what Nova saved since; the backup is there for
you to restore with `nosa_vault.py restore`.

Limits: CHANGES_PER_DAY changes a day, one STOP file pauses everything (`python nosa_auto.py stop`), and a rollback
that can't be done cleanly pauses auto mode until you look.

    python nosa_auto.py status|stop|resume <vault>
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

import nosa_health
import nosa_policy
import nosa_vault

FOLDER = "auto"
CHANGES_PER_DAY = 5
WATCH_HOURS = 24
BACKUPS_KEPT = 10
STOP_FILE = "STOP"
WATCHING, KEPT, ROLLED_BACK, STUCK = "watching", "kept", "rolled back", "stuck"


@dataclass(frozen=True)
class Applied:
    id: str
    title: str
    branch: str
    before: str  # live HEAD before the change
    after: str  # live HEAD after it
    applied_at: str  # ISO minutes
    backup: str
    files: list[str] = field(default_factory=list)
    state: str = WATCHING
    note: str = ""

    def applied(self) -> datetime:
        return datetime.fromisoformat(self.applied_at)

    def line(self) -> str:
        return f"{self.applied_at} {self.state}: {self.title} ({self.branch})" + (f": {self.note}" if self.note else "")


class AutoLedger:
    """Every change auto mode made, oldest first, in <vault>/auto/ledger.json (written whole, atomically)."""

    def __init__(self, vault: Path) -> None:
        self.path = vault / FOLDER / "ledger.json"

    def entries(self) -> list[Applied]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [Applied(**item) for item in raw if isinstance(item, dict)]

    def _save(self, entries: list[Applied]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".part")
        partial.write_text(json.dumps([asdict(entry) for entry in entries], indent=1), encoding="utf-8")
        partial.replace(self.path)

    def add(self, entry: Applied) -> None:
        self._save([*self.entries(), entry])

    def update(self, entry_id: str, **changes: str) -> Applied:
        entries = self.entries()
        index = next(i for i, entry in enumerate(entries) if entry.id == entry_id)
        entries[index] = replace(entries[index], **changes)
        self._save(entries)
        return entries[index]

    def watching(self) -> list[Applied]:
        return [entry for entry in self.entries() if entry.state == WATCHING]

    def applied_on(self, day: datetime) -> int:
        return sum(1 for entry in self.entries() if entry.applied().date() == day.date())


# ---------- kill switch ----------

def paused(vault: Path) -> str:
    """Why auto mode is paused ("" when it isn't)."""
    try:
        return (vault / FOLDER / STOP_FILE).read_text(encoding="utf-8").strip() or "paused"
    except OSError:
        return ""


def pause(vault: Path, reason: str) -> None:
    (vault / FOLDER).mkdir(parents=True, exist_ok=True)
    (vault / FOLDER / STOP_FILE).write_text(reason + "\n", encoding="utf-8")


def resume(vault: Path) -> None:
    (vault / FOLDER / STOP_FILE).unlink(missing_ok=True)


def may_apply(vault: Path, now: datetime) -> str:
    """"" when another change may go in now, else why not."""
    reason = paused(vault)
    if reason:
        return f"auto mode is paused: {reason}"
    if AutoLedger(vault).applied_on(now) >= CHANGES_PER_DAY:
        return f"{CHANGES_PER_DAY} changes went in today already"
    return ""


# ---------- git on the live checkout ----------

def git(folder: Path, *args: str) -> str:
    """git with hooks off: a hook in the live checkout would run code no judge looked at."""
    with tempfile.TemporaryDirectory(prefix="nosa-no-hooks-") as no_hooks:
        done = subprocess.run(["git", "-C", str(folder), "-c", f"core.hooksPath={no_hooks}",
                               "-c", "user.name=NOSA auto mode", "-c", "user.email=nosa@localhost", *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if done.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {(done.stderr or done.stdout).strip()[-300:]}")
    return done.stdout


def apply_change(live: Path, branch: str, title: str, change_id: str, vault: Path, data_dir: Path,
                 now: datetime | None = None) -> Applied:
    """Backs up Nova's data, then fast-forwards the live checkout to `branch`. Raises RuntimeError (nothing
    changed) when the checkout isn't clean or the branch isn't a fast-forward of it."""
    now = now or datetime.now()
    if git(live, "status", "--porcelain").strip():
        raise RuntimeError("the live checkout has uncommitted changes")
    before = git(live, "rev-parse", "HEAD").strip()
    if git(live, "merge-base", before, branch).strip() != before:
        raise RuntimeError(f"{branch} wasn't made from the live checkout's current code")
    backup = nosa_vault.back_up(data_dir, vault / FOLDER / "backups", repo=live, now=now, keep=BACKUPS_KEPT) \
        if data_dir.is_dir() else None
    git(live, "merge", "--ff-only", "-q", branch)
    after = git(live, "rev-parse", "HEAD").strip()
    files = [line for line in git(live, "diff", "--name-only", before, after).splitlines() if line]
    entry = Applied(change_id, title, branch, before, after, now.isoformat(timespec="minutes"),
                    str(backup or ""), files)
    AutoLedger(vault).add(entry)
    return entry


def roll_back(live: Path, entry: Applied, vault: Path, reason: str) -> Applied:
    """Reverts exactly that change's commits in the live checkout. If that can't be done cleanly (a later change
    touched the same lines, or the checkout isn't clean), nothing is left half-done: auto mode pauses for you."""
    ledger = AutoLedger(vault)
    try:
        if git(live, "status", "--porcelain").strip():
            raise RuntimeError("the live checkout has uncommitted changes")
        git(live, "revert", "--no-edit", f"{entry.before}..{entry.after}")
    except RuntimeError as exc:
        try:
            git(live, "revert", "--abort")
        except RuntimeError:
            pass  # nothing was in progress
        note = f"{reason}; the rollback couldn't be done cleanly ({exc})"
        pause(vault, f"rolling back {entry.title} needs you: {note}")
        return ledger.update(entry.id, state=STUCK, note=note)
    return ledger.update(entry.id, state=ROLLED_BACK, note=reason)


def watch_over(entry: Applied, now: datetime) -> bool:
    return now - entry.applied() >= timedelta(hours=WATCH_HOURS)


def note_alert(vault: Path, text: str, now: datetime) -> None:
    """Every alert also lands in <vault>/auto/alerts.md, so nothing depends on the phone getting it."""
    (vault / FOLDER).mkdir(parents=True, exist_ok=True)
    with open(vault / FOLDER / "alerts.md", "a", encoding="utf-8") as alerts:
        alerts.write(f"- {now:%Y-%m-%d %H:%M} {text}\n")


def watch(live: Path, vault: Path, data_dir: Path, now: datetime | None = None,
          alert: Callable[[str], None] = print, restart: Callable[[], None] | None = None) -> list[str]:
    """Looks at every change still being watched, newest first: worse → rolled back (and auto mode paused when
    Nova reached for a host off the allow list); a full day without getting worse → kept. Returns a line each."""
    now = now or datetime.now()
    ledger, lines, rolled = AutoLedger(vault), [], False
    for entry in reversed(ledger.watching()):
        verdict = nosa_health.check(data_dir, entry.applied(), now, entry.files)
        if verdict.worse:
            if verdict.refused_host:
                pause(vault, verdict.reason)
            done = roll_back(live, entry, vault, verdict.reason)
            rolled |= done.state == ROLLED_BACK
            text = (f"Rolled back {entry.title}: {verdict.reason}." if done.state == ROLLED_BACK
                    else f"{entry.title} needs you: {done.note}. Auto mode is paused.")
            note_alert(vault, text, now)
            alert(text)
            lines.append(text)
        elif watch_over(entry, now):
            ledger.update(entry.id, state=KEPT, note=verdict.reason)
            lines.append(f"Kept {entry.title}: {verdict.reason}.")
    if rolled and restart:
        restart()
    return lines


def status(vault: Path) -> str:
    entries = AutoLedger(vault).entries()
    lines = [f"Auto mode: {'paused (' + paused(vault) + ')' if paused(vault) else 'on'}.", nosa_policy.load(vault).line()]
    lines += [f"- {entry.line()}" for entry in entries[-15:]] or ["- no changes yet"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2 or args[0] not in ("status", "stop", "resume"):
        print(__doc__)
        return 2
    command, vault = args[0], Path(args[1])
    if command == "stop":
        pause(vault, f"stopped by you, {datetime.now():%Y-%m-%d %H:%M}")
    elif command == "resume":
        resume(vault)
    print(status(vault))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Self-upgrades (self_upgrade.py has the files and the asking): the workshop PC builds what the owner asked for, and
the main PC puts in only what the owner approved, or takes it back out.

    python nosa_upgrade.py workshop <nosa> <mirror> <vault>     the laptop: builds each request as it arrives
    python nosa_upgrade.py build <nosa> <mirror> <vault> <id>   the laptop: builds one request now
    python nosa_upgrade.py install <live> <vault> <id>          the main PC: puts an approved upgrade in
    python nosa_upgrade.py rollback <live> <vault> [last|<id>]  the main PC: takes an upgrade back out
    python nosa_upgrade.py list                                 what's asked, ready, answered and installed
    --shared <folder>: the shared folder, when it isn't the one in Nova's settings; --model: the brain check's model

The laptop's checkout (the mirror) has to be at the commit the main PC runs, so what's checked is what goes in. A
build is self-coding's attempt (a worktree, Claude Code with file tools only, every judge, evaluate.py included) under
nosa_lock, in its own process: a stop ends that build, not the workshop. Install takes only the exact commit the owner
approved, fast-forwards the live checkout after backing up Nova's data (nosa_auto.apply_change) and asks nosa_live to
restart Nova; on a PC where NOSA's hourly watch runs, it looks after the change like any other. Rollback reverts one
change (nosa_auto.roll_back).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import nosa_auto
import nosa_live
import nosa_selfcode
import self_upgrade
from atomic_file import atomic_write
from nosa_autorun import JudgeSet, Writer
from nosa_finder import Work
from pc_sync import this_pc

PATHS_NEEDED = {"workshop": (3, 3), "build": (4, 4), "install": (3, 3), "rollback": (2, 3), "list": (0, 0)}
# nosa_live picks up a restart request; a Nova started any other way doesn't see it
RESTART_NOTE = "If nosa_live runs Nova she restarts by herself in a few seconds; if not, close and reopen her."
WORKSHOP_POLL_SECONDS = 15
RETRY_AFTER_SECONDS = 10 * 60
SUMMARY_LINES = 2  # self-coding asks the writer to end with what it changed and why
SUMMARY_CHARS = 400
VERDICT_CHARS = 500
TITLE_CHARS = 80
BUILD_JOB, INSTALL_JOB, ROLLBACK_JOB = "upgrade", "upgrade install", "upgrade rollback"
BUNDLE_HEAD = re.compile(r"([0-9a-f]{40}) (refs/heads/nova-fix/[\w./-]+)")
UPGRADE_BRANCH = re.compile(r"nova-fix/[\w.-]+")


# ---------- the workshop (the laptop) ----------

def pending(shared: Path) -> list[dict]:
    """Requests the workshop hasn't reported on yet, oldest first."""
    return [entry for entry in self_upgrade.every(shared, "requests")
            if not self_upgrade.file_for(shared, "ready", entry["id"]).exists()]


def request_problem(entry: dict, mirror_head: str) -> str:
    words = entry.get("words")
    if not isinstance(words, str) or self_upgrade.vague_reason(" ".join(words.split())):
        return "the request's words can't be built from"
    base = str(entry.get("base"))
    if not self_upgrade.COMMIT.fullmatch(base):
        return "the request doesn't name the commit Nova runs on"
    if base != mirror_head:
        return (f"this PC's copy of Nova is at {mirror_head[:8]} but the main PC runs {base[:8]}; they have to match "
                "so what's checked is what goes in")
    return ""


def changed_files(repo: Path, base: str, commit: str) -> list[dict]:
    files = []
    for line in nosa_auto.git(repo, "diff", "--numstat", "--no-renames", base, commit).splitlines():
        added, removed, path = (line.split("\t", 2) + ["", ""])[:3]
        if path:
            files.append({"path": path, "added": int(added) if added.isdigit() else 0,
                          "removed": int(removed) if removed.isdigit() else 0})
    return files


def writer_summary(said: str) -> str:
    lines = [line.strip() for line in said.splitlines() if line.strip()]
    return " ".join(lines[-SUMMARY_LINES:])[:SUMMARY_CHARS]


def write_bundle(repo: Path, branch: str, base: str, target: Path) -> None:
    """The upgrade's commits alone (the main PC already has the base), swapped in whole."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f".{target.name}.part")
    nosa_auto.git(repo, "bundle", "create", "-q", str(partial), f"refs/heads/{branch}", f"^{base}")
    os.replace(partial, target)


def build(entry: dict, mirror: Path, shared: Path, write: Writer, judges: JudgeSet, root: Path,
          now: datetime | None = None) -> dict:
    """Builds one request on the mirror and writes the workshop's report; a passed build's bundle is written first,
    so a report never points at a bundle that isn't there."""
    now = now or datetime.now()
    report = {"id": entry["id"], "words": str(entry.get("words"))[:self_upgrade.MAX_CHARS],
              "base": str(entry.get("base")), "branch": "", "commit": "", "passed": False, "verdicts": [], "files": [],
              "summary": "", "pc": this_pc(), "at": now.isoformat(timespec="seconds")}
    problem = request_problem(entry, nosa_auto.git(mirror, "rev-parse", "HEAD").strip())
    if problem:
        report["refused"] = problem
    else:
        words = " ".join(entry["words"].split())
        task = nosa_selfcode.Task(entry["id"], "owner", words[:TITLE_CHARS],
                                  f"The owner asked for this change to Nova, in their own words: {words}")
        proposal = nosa_selfcode.attempt(task, mirror, write, judges(Work(task), None), root, now)
        commit = nosa_auto.git(mirror, "rev-parse", f"refs/heads/{proposal.branch}").strip() if proposal.changed else ""
        report.update(branch=proposal.branch if commit else "", commit=commit, passed=proposal.passed,
                      verdicts=[{"check": name, "passed": ok, "said": detail[:VERDICT_CHARS]}
                                for name, ok, detail in proposal.verdicts],
                      files=changed_files(mirror, report["base"], commit) if commit else [],
                      summary=writer_summary(proposal.writer_said))
        if proposal.passed:
            write_bundle(mirror, proposal.branch, report["base"],
                         self_upgrade.file_for(shared, "ready", entry["id"], ".bundle"))
    atomic_write(self_upgrade.file_for(shared, "ready", entry["id"]), json.dumps(report, indent=1))
    return report


def tidy(mirror: Path, shared: Path) -> list[str]:
    """Discarded upgrades: the branch and the bundle go, and the report says so."""
    lines = []
    for answer in self_upgrade.every(shared, "answers"):
        report_file = self_upgrade.file_for(shared, "ready", answer["id"])
        report = self_upgrade.read(report_file)
        if answer.get("install") is not False or report is None or report.get("discarded"):
            continue
        branch = str(report.get("branch") or "")
        if UPGRADE_BRANCH.fullmatch(branch) and nosa_auto.git(mirror, "branch", "--list", branch).strip():
            nosa_auto.git(mirror, "branch", "-D", branch)
        self_upgrade.file_for(shared, "ready", answer["id"], ".bundle").unlink(missing_ok=True)
        atomic_write(report_file, json.dumps({**report, "discarded": True}, indent=1))
        lines.append(f"Discarded {answer['id']}: {str(report.get('words'))[:TITLE_CHARS]}")
    return lines


class Workshop:
    """One look at a time: tidy up discards, then build the oldest new request (in its own process). A request
    that couldn't be built (another NOSA job ran, the integrity task was due) is tried again RETRY_AFTER_SECONDS on."""

    def __init__(self, mirror: Path, shared: Path, start_build: Callable[[str], int],
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.mirror, self.shared, self.start_build, self.clock = mirror, shared, start_build, clock
        self.tried: dict[str, float] = {}

    def step(self) -> list[str]:
        lines = tidy(self.mirror, self.shared)
        for entry in pending(self.shared):
            last = self.tried.get(entry["id"])
            if last is not None and self.clock() - last < RETRY_AFTER_SECONDS:
                continue
            self.tried[entry["id"]] = self.clock()
            code = self.start_build(entry["id"])
            lines.append(f"{entry['id']}: built" if code == 0 else
                         f"{entry['id']}: not built this time (exit code {code}); trying again in "
                         f"{RETRY_AFTER_SECONDS // 60} minutes")
            break
        return lines


# ---------- install and rollback (the main PC) ----------

def approval_problem(report: dict | None, answer: dict | None) -> str:
    if report is None:
        return "the workshop hasn't reported on it (or it hasn't synced yet)"
    if not report.get("passed"):
        return "it didn't pass every check"
    if answer is None:
        return "you haven't answered it yet"
    if answer.get("install") is not True:
        return "you chose to discard it"
    if answer.get("commit") != report.get("commit") or answer.get("base") != report.get("base"):
        return "your answer doesn't match the upgrade the workshop built"
    return ""


def live_problem(live: Path, vault: Path, base: str) -> str:
    if nosa_auto.paused(vault):
        return f"NOSA is stopped ({nosa_auto.paused(vault)}); resume it with: python nosa_auto.py resume {vault}"
    head = nosa_auto.git(live, "rev-parse", "HEAD").strip()
    if head != base:
        return f"Nova's code moved since it was built (it's at {head[:8]}, the upgrade was built on {base[:8]}); ask again"
    if nosa_auto.git(live, "status", "--porcelain").strip():
        return "the live checkout has uncommitted changes"
    return ""


def fetch_approved(live: Path, bundle: Path, commit: str, upgrade: str) -> str:
    """The approved commit, out of the bundle, as branch nova-upgrade/<id>. Raises RuntimeError otherwise."""
    heads = [BUNDLE_HEAD.fullmatch(line.strip())
             for line in nosa_auto.git(live, "bundle", "list-heads", str(bundle)).splitlines() if line.strip()]
    if len(heads) != 1 or heads[0] is None or heads[0].group(1) != commit:
        raise RuntimeError("the bundle doesn't hold the commit you approved")
    nosa_auto.git(live, "bundle", "verify", str(bundle))
    branch = f"nova-upgrade/{upgrade}"
    nosa_auto.git(live, "fetch", "-q", "--no-tags", str(bundle), f"+{heads[0].group(2)}:refs/heads/{branch}")
    if nosa_auto.git(live, "rev-parse", f"refs/heads/{branch}").strip() != commit:
        nosa_auto.git(live, "branch", "-D", branch)
        raise RuntimeError("what came out of the bundle isn't the commit you approved")
    return branch


def install(live: Path, vault: Path, data: Path, shared: Path, upgrade: str, now: datetime | None = None,
            restart: Callable[[], None] | None = None) -> str:
    now = now or datetime.now()
    if not self_upgrade.ID.fullmatch(upgrade):
        return f"Not installed: {upgrade} isn't an upgrade's id (they look like up-0123456789)."
    if self_upgrade.file_for(shared, "installed", upgrade).exists():
        return "Not installed: it's in already."
    report = self_upgrade.read(self_upgrade.file_for(shared, "ready", upgrade))
    answer = self_upgrade.read(self_upgrade.file_for(shared, "answers", upgrade))
    bundle = self_upgrade.file_for(shared, "ready", upgrade, ".bundle")
    problem = approval_problem(report, answer) or live_problem(live, vault, str(report["base"])) or (
        "" if bundle.is_file() else "its bundle hasn't synced to this PC yet")
    if problem:
        return f"Not installed: {problem}."
    try:
        branch = fetch_approved(live, bundle, str(report["commit"]), upgrade)
        entry = nosa_auto.apply_change(live, branch, str(report["words"])[:TITLE_CHARS], upgrade, vault, data, now)
    except RuntimeError as exc:
        return f"Not installed: {exc}."
    atomic_write(self_upgrade.file_for(shared, "installed", upgrade), json.dumps(
        {"id": upgrade, "before": entry.before, "after": entry.after, "files": entry.files, "pc": this_pc(),
         "at": now.isoformat(timespec="seconds")}, indent=1))
    (restart or (lambda: nosa_live.request_restart(vault)))()
    return (f"Installed: {entry.title} ({len(entry.files)} file(s)). {RESTART_NOTE} "
            f"To take it out: python nosa_upgrade.py rollback {live} {vault} {upgrade}")


def rollback(live: Path, vault: Path, which: str = "last", restart: Callable[[], None] | None = None) -> str:
    """Takes out the newest change still in (which="last") or the one with that id."""
    still_in = [entry for entry in nosa_auto.AutoLedger(vault).entries()
                if entry.state in (nosa_auto.WATCHING, nosa_auto.KEPT)]
    chosen = (still_in[-1] if still_in else None) if which == "last" else next(
        (entry for entry in still_in if entry.id == which), None)
    if chosen is None:
        return "Nothing to roll back." if which == "last" else f"No change called {which} is in."
    done = nosa_auto.roll_back(live, chosen, vault, "rolled back by you")
    if done.state != nosa_auto.ROLLED_BACK:
        return f"Couldn't roll back {chosen.title} cleanly: {done.note}. NOSA is stopped until you look."
    (restart or (lambda: nosa_live.request_restart(vault)))()
    return f"Rolled back {chosen.title}. {RESTART_NOTE}"


def overview(shared: Path) -> list[str]:
    return [f"{entry['id']}  {str(entry.get('at'))[:16]}  {self_upgrade.state(shared, entry['id']):<28}  "
            f"{str(entry.get('words'))[:70]}" for entry in self_upgrade.every(shared, "requests")] or [
        "No upgrade requests yet."]


# ---------- the commands ----------

def _shared(option: Path | None) -> Path | None:
    if option is not None:
        return option.resolve()
    from data_folder import data_dir
    from nosa_finder import shared_folder
    return shared_folder(data_dir())


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - the real Claude Code, judges, Docker and Ollama
    import argparse

    import nosa_lock

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("workshop", "build", "install", "rollback", "list"))
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--shared", type=Path)
    parser.add_argument("--model", default="qwen3:8b")
    options = parser.parse_args(argv)
    least, most = PATHS_NEEDED[options.command]
    if not least <= len(options.paths) <= most:
        parser.error(f"{options.command} takes {least}{'' if least == most else f' to {most}'} paths (--help lists them)")
    shared = _shared(options.shared)
    if shared is None:
        print("No shared folder: turn on Settings → Share with my other PC, or pass --shared <folder>.")
        return 2
    if options.command == "list":
        print("\n".join(overview(shared)))
        return 0
    if options.command == "workshop":
        return _workshop(options, shared)
    vault = Path(options.paths[2 if options.command == "build" else 1]).resolve()
    job = {"build": BUILD_JOB, "install": INSTALL_JOB, "rollback": ROLLBACK_JOB}[options.command]
    try:
        with nosa_lock.held(vault, job):
            line = _run(options, shared, vault)
    except nosa_lock.Busy as exc:
        print(f"Skipped: {exc}.")
        return 2
    print(line)
    return 0 if not line.startswith(("Not ", "No ", "Skipped", "Couldn't")) else 1


def _run(options, shared: Path, vault: Path) -> str:  # pragma: no cover - part of main  # noqa: ANN001
    from data_folder import data_dir

    data = data_dir()
    if options.command == "install":
        live, _vault, upgrade = options.paths
        return install(Path(live).resolve(), vault, data, shared, upgrade)
    if options.command == "rollback":
        live = Path(options.paths[0]).resolve()
        return rollback(live, vault, options.paths[2] if len(options.paths) > 2 else "last")
    import tempfile

    import claude_code
    from nosa_autorun import auto_judges
    nosa, mirror, _vault, upgrade = (options.paths[0], options.paths[1], options.paths[2], options.paths[3])
    nosa, mirror = Path(nosa).resolve(), Path(mirror).resolve()
    entry = self_upgrade.read(self_upgrade.file_for(shared, "requests", upgrade)) if self_upgrade.ID.fullmatch(upgrade) else None
    if entry is None or entry.get("id") != upgrade:
        return f"Skipped: there's no request called {upgrade}."
    command = claude_code.find()
    if not command:
        return "Skipped: Claude Code isn't installed on this PC."
    try:
        # the shared folder holds the owner's answers: the writer gets no look at them, even when it isn't the brain's
        writer = nosa_selfcode.claude_writer(command, [*nosa_selfcode.private_folders(vault, data, mirror), shared])
    except RuntimeError as exc:
        return f"Skipped: {exc}"
    with tempfile.TemporaryDirectory(prefix="nova-upgrade-", ignore_cleanup_errors=True) as scratch:
        report = build(entry, mirror, shared, writer, auto_judges(nosa, vault, options.model), Path(scratch))
    if report.get("refused"):
        return f"Couldn't build {upgrade}: {report['refused']}."
    return f"{upgrade}: " + ("ready for the owner's answer" if report["passed"] else "didn't pass; nothing to install")


def _workshop(options, shared: Path) -> int:  # pragma: no cover - runs until it's closed  # noqa: ANN001
    nosa, mirror, vault = (Path(path).resolve() for path in options.paths[:3])

    def start_build(upgrade: str) -> int:
        return subprocess.run([sys.executable, str(Path(__file__).resolve()), "build", str(nosa), str(mirror),
                               str(vault), upgrade, "--shared", str(shared), "--model", options.model]).returncode

    workshop = Workshop(mirror, shared, start_build)
    print(f"Workshop open: building self-upgrade requests from {shared} on {mirror}. Close this window to stop.")
    while True:
        for line in workshop.step():
            print(f"{datetime.now():%H:%M} {line}")
        time.sleep(WORKSHOP_POLL_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())

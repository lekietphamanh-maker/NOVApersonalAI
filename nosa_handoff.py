"""Approval-first self-coding: one change from your request to the live Nova, with the writer kept apart.
(docs/stabilize/APPROVAL_FIRST.md, steps 3 and 4.)

    python nosa_handoff.py export  <live> <vault> <work> "<what to change>"   your account
    python nosa_handoff.py write   <work> <task id> [--model qwen3:8b]        as nosa-writer
    python nosa_handoff.py recheck <live> <vault> <work> <task id>            your account
    python nosa_handoff.py approve <vault> <task id> <diff sha256>            you, after reading the proposal
    python nosa_handoff.py apply   <live> <vault> <data> <work> <task id>     your account

- export: a plain copy of the live HEAD (git archive: no .git, no hooks) into <work>/inbox/<id>/code, beside
  task.json. The Vault keeps its own copy of task.json; the writer can change the inbox, so nothing later trusts it.
- write: copies the inbox code to <work>/writing/<id>, lets Claude Code change it, runs the off-limits and tests
  judges there, and leaves <work>/outbox/<id>/change.diff and report.json. It never reads the Vault or the live Nova.
- recheck: everything from the outbox is untrusted. It checks the diff's SHA-256 and base against the Vault's
  record, applies the diff to a fresh copy of the base, and runs the off-limits and test-lock checks itself. The
  proposal goes to <vault>/handoff/<id>/proposal.md and Memo's Changes tab.
- approve: stores your approval of that exact diff SHA-256, only if the recheck passed for it.
- apply: only if the diff on disk still has the approved SHA-256, the live checkout is clean and at the approved
  base, and `git apply --check` passes. It backs up Nova's data, commits the change (hooks off), and puts it in the
  auto-mode ledger, so the 24-hour watch and rollback take over. Nothing is ever pushed.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

import nosa_auto
import nosa_judges
import nosa_lock
import nosa_selfcode
import nosa_vault
from nosa_selfcode import Task

FOLDER = "handoff"
INBOX, OUTBOX, WRITING = "inbox", "outbox", "writing"
DIFF_FILE, REPORT_FILE, TASK_FILE = "change.diff", "report.json", "task.json"
RECHECK_FILE, APPROVAL_FILE, PROPOSAL_FILE = "recheck.json", "approval.json", "proposal.md"


class HandoffError(RuntimeError):
    pass


@dataclass(frozen=True)
class Exported:
    task: Task
    base: str  # live HEAD when exported
    base_tree: str  # git's id of that commit's tree
    exported_at: str


@dataclass(frozen=True)
class Recheck:
    task_id: str
    diff_sha256: str
    base: str
    passed: bool
    lines: list[str]
    changed: list[str]
    checked_at: str


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_bytes(folder: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, timeout=300)
    if done.returncode != 0:
        raise HandoffError(f"git {args[0]} failed: {done.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    return done.stdout


def _create_json(path: Path, value: dict) -> None:
    """Never overwrites: a second export or approval of the same task is refused, not merged."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as created:
        json.dump(value, created, indent=1)


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HandoffError(f"couldn't read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise HandoffError(f"{path} isn't a JSON object")
    return value


def unpack_commit(repo: Path, commit: str, target: Path) -> None:
    """Files of one commit, without .git: only plain files and folders, every path inside target."""
    archive = tarfile.open(fileobj=io.BytesIO(_git_bytes(repo, "archive", "--format=tar", commit)))
    target.mkdir(parents=True)
    for member in archive.getmembers():
        path = PurePosixPath(member.name)
        if member.type in (tarfile.XGLTYPE, tarfile.XHDTYPE):
            continue
        if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
            raise HandoffError(f"won't unpack {member.name}: only plain files and folders inside the copy")
        destination = target.joinpath(*path.parts)
        if member.isdir():
            destination.mkdir(parents=True, exist_ok=True)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        source = archive.extractfile(member)
        destination.write_bytes(source.read() if source else b"")


def _vault_task(vault: Path, task_id: str) -> Exported:
    raw = _read_json(vault / FOLDER / task_id / TASK_FILE)
    return Exported(Task(**raw["task"]), raw["base"], raw["base_tree"], raw["exported_at"])


# ---------- 1. export (your account) ----------

def export(live: Path, vault: Path, work: Path, request: str, now: datetime | None = None) -> Exported:
    now = now or datetime.now()
    text = request.strip()
    if not text:
        raise HandoffError("say what to change")
    task = Task(nosa_selfcode.task_id("owner", text), "owner", text.splitlines()[0][:80], text)
    base = nosa_auto.git(live, "rev-parse", "HEAD").strip()
    exported = Exported(task, base, nosa_auto.git(live, "rev-parse", "HEAD^{tree}").strip(),
                        now.isoformat(timespec="seconds"))
    inbox = work / INBOX / task.id
    if inbox.exists() or (vault / FOLDER / task.id).exists():
        raise HandoffError(f"task {task.id} was exported already")
    _create_json(vault / FOLDER / task.id / TASK_FILE, asdict(exported))
    unpack_commit(live, base, inbox / "code")
    _create_json(inbox / TASK_FILE, asdict(exported))
    return exported


# ---------- 2. write and judge (nosa-writer) ----------

def writer_judges() -> list[tuple[str, nosa_judges.Judge]]:
    """The judges the writer's account can run: the Vault's test lock is checked again in yours."""
    return [("tests", nosa_judges.tests_judge())]


def write(work: Path, task_id: str, writer: nosa_selfcode.Writer,
          judges: list[tuple[str, nosa_judges.Judge]] | None = None) -> dict:
    inbox, outbox, folder = work / INBOX / task_id, work / OUTBOX / task_id, work / WRITING / task_id
    if outbox.exists() or folder.exists():
        raise HandoffError(f"task {task_id} was written already")
    task = _read_json(inbox / TASK_FILE)
    shutil.copytree(inbox / "code", folder)
    nosa_selfcode.git(folder, "init", "-q")
    nosa_selfcode.stage_all(folder)
    nosa_selfcode.commit_staged(folder, f"base {task['base']}")
    try:
        said = writer(nosa_selfcode.INSTRUCTIONS + task["task"]["detail"], folder)
    except RuntimeError as exc:
        said = f"Claude Code didn't finish: {exc}"
    changed = nosa_selfcode.stage_all(folder)
    off_limits = [("off-limits", nosa_judges.off_limits_judge(inbox / "code"))]
    verdicts = (nosa_selfcode.judge_all([*off_limits, *(writer_judges() if judges is None else judges)], folder, changed)
                if changed else [("change", False, "Claude Code changed nothing")])
    diff = _git_bytes(folder, "diff", "--cached", "--binary")
    outbox.mkdir(parents=True)
    (outbox / DIFF_FILE).write_bytes(diff)
    report = {"task_id": task_id, "base": task["base"], "diff_sha256": sha256(diff), "changed": changed,
              "verdicts": [list(verdict) for verdict in verdicts], "writer_said": said}
    _create_json(outbox / REPORT_FILE, report)
    return report


# ---------- 3. recheck (your account) ----------

def _apply_to_fresh_copy(live: Path, base: str, diff: bytes, root: Path) -> tuple[Path, list[str]]:
    copy = root / "copy"
    unpack_commit(live, base, copy)
    nosa_selfcode.git(copy, "init", "-q")
    nosa_selfcode.stage_all(copy)
    nosa_selfcode.commit_staged(copy, f"base {base}")
    patch = root / DIFF_FILE
    patch.write_bytes(diff)
    _git_bytes(copy, "apply", "--check", str(patch))
    _git_bytes(copy, "apply", "--index", str(patch))
    changed = [line for line in nosa_selfcode.git(copy, "diff", "--cached", "--name-only").splitlines() if line]
    return copy, changed


def _check_on_fresh_copy(live: Path, vault: Path, base: str, diff: bytes, root: Path,
                         problems: list[str]) -> tuple[list[str], list[str]]:
    try:
        copy, changed = _apply_to_fresh_copy(live, base, diff, root)
    except HandoffError as exc:
        return [*problems, f"the diff doesn't apply to the exported base: {exc}"], []
    base_copy = root / "base"
    unpack_commit(live, base, base_copy)
    return [*problems,
            *nosa_judges.off_limits_problems(changed, lambda path: nosa_judges._read(base_copy / path),
                                             lambda path: nosa_judges._read(copy / path)),
            *(f"test lock: {change}" for change in nosa_vault.lock_changes(copy, vault))], changed


def recheck(live: Path, vault: Path, work: Path, task_id: str, now: datetime | None = None) -> Recheck:
    now = now or datetime.now()
    exported = _vault_task(vault, task_id)
    outbox = work / OUTBOX / task_id
    report = _read_json(outbox / REPORT_FILE)
    diff = (outbox / DIFF_FILE).read_bytes()
    digest = sha256(diff)
    problems: list[str] = []
    if report.get("diff_sha256") != digest:
        problems.append("the report's diff SHA-256 doesn't match change.diff")
    if report.get("base") != exported.base:
        problems.append(f"the report's base {report.get('base')} isn't the exported {exported.base}")
    verdicts = report.get("verdicts")
    if not isinstance(verdicts, list) or not verdicts:
        problems.append("the writer reported no judges")
    else:
        problems += [f"the writer's judge didn't pass: {verdict}" for verdict in verdicts
                     if not (isinstance(verdict, list) and len(verdict) == 3 and verdict[1] is True)]
    changed: list[str] = []
    if not diff.strip():
        problems.append("the diff changes nothing")
    else:
        with tempfile.TemporaryDirectory(prefix="nosa-recheck-") as scratch:
            problems, changed = _check_on_fresh_copy(live, vault, exported.base, diff, Path(scratch), problems)
    result = Recheck(task_id, digest, exported.base, not problems, problems or ["every check passed"], changed,
                     now.isoformat(timespec="seconds"))
    _save_recheck(vault, exported, result, report, diff, now)
    return result


def _save_recheck(vault: Path, exported: Exported, result: Recheck, report: dict, diff: bytes,
                  now: datetime) -> None:
    folder = vault / FOLDER / result.task_id
    (folder / RECHECK_FILE).write_text(json.dumps(asdict(result), indent=1), encoding="utf-8")
    state = "READY FOR YOUR APPROVAL" if result.passed else "REJECTED"
    lines = [f"# {state}: {exported.task.title}", "", f"- Task id: {result.task_id}", f"- Base: {result.base}",
             f"- Diff SHA-256: {result.diff_sha256}", f"- Files: {', '.join(result.changed) or 'none'}", "",
             "## Your account's checks", "", *(f"- {line}" for line in result.lines), "",
             "## The writer's judges (reported by the writer's account)", "",
             *(f"- {verdict}" for verdict in report.get("verdicts", [])), "", "## Task", "", "```text",
             exported.task.detail, "```", "", "## Diff", "", "```diff",
             nosa_selfcode.shortened(diff.decode("utf-8", "replace")), "```", ""]
    if result.passed:
        lines += ["To approve exactly this change:", "",
                  f"    python nosa_handoff.py approve <vault> {result.task_id} {result.diff_sha256}", ""]
    (folder / PROPOSAL_FILE).write_text("\n".join(lines), encoding="utf-8")
    outcome = "waiting for your approval" if result.passed else "rejected by the recheck"
    changelog = vault / nosa_auto.FOLDER / "changelog.md"
    changelog.parent.mkdir(parents=True, exist_ok=True)
    with open(changelog, "a", encoding="utf-8") as log:
        log.write(f"- {now:%Y-%m-%d %H:%M} **{outcome}** {exported.task.title} ({exported.task.source}) "
                  f"-> {FOLDER}/{result.task_id}/{PROPOSAL_FILE}\n")


# ---------- 4. approve and apply (you, then your account) ----------

def approve(vault: Path, task_id: str, diff_sha256: str, now: datetime | None = None) -> str:
    now = now or datetime.now()
    checked = _read_json(vault / FOLDER / task_id / RECHECK_FILE)
    if not checked.get("passed"):
        raise HandoffError("the recheck didn't pass, so there is nothing to approve")
    if checked.get("diff_sha256") != diff_sha256:
        raise HandoffError(f"that isn't the rechecked diff ({checked.get('diff_sha256')})")
    _create_json(vault / FOLDER / task_id / APPROVAL_FILE,
                 {"diff_sha256": diff_sha256, "base": checked["base"], "approved_at": now.isoformat(timespec="seconds")})
    return f"approved {task_id}: diff {diff_sha256} on base {checked['base']}"


def apply(live: Path, vault: Path, data: Path, work: Path, task_id: str,
          now: datetime | None = None) -> nosa_auto.Applied:
    now = now or datetime.now()
    exported = _vault_task(vault, task_id)
    approval = _read_json(vault / FOLDER / task_id / APPROVAL_FILE)
    checked = _read_json(vault / FOLDER / task_id / RECHECK_FILE)
    if not checked.get("passed") or checked.get("diff_sha256") != approval["diff_sha256"]:
        raise HandoffError("the latest recheck didn't pass for the approved diff")
    if any(entry.id == task_id for entry in nosa_auto.AutoLedger(vault).entries()):
        raise HandoffError(f"task {task_id} was applied already")
    diff = (work / OUTBOX / task_id / DIFF_FILE).read_bytes()
    if sha256(diff) != approval["diff_sha256"]:
        raise HandoffError("change.diff isn't the diff you approved")
    why_not = nosa_auto.may_apply(vault, now)
    if why_not:
        raise HandoffError(why_not)
    if nosa_auto.git(live, "status", "--porcelain").strip():
        raise HandoffError("the live checkout has uncommitted changes")
    before = nosa_auto.git(live, "rev-parse", "HEAD").strip()
    if before != approval["base"]:
        raise HandoffError(f"the live checkout moved to {before} since the approved base {approval['base']}")
    with tempfile.TemporaryDirectory(prefix="nosa-apply-") as scratch:
        patch = Path(scratch) / DIFF_FILE
        patch.write_bytes(diff)
        _git_bytes(live, "apply", "--check", str(patch))
        backup = (nosa_vault.back_up(data, vault / nosa_auto.FOLDER / "backups", repo=live, now=now,
                                     keep=nosa_auto.BACKUPS_KEPT) if data.is_dir() else "")
        _git_bytes(live, "apply", "--index", str(patch))
    try:
        nosa_auto.git(live, "commit", "-q", "--no-verify", "-m",
                      f"NOSA: {exported.task.title}\n\nApproved change {task_id}, diff sha256 {approval['diff_sha256']}.")
    except RuntimeError:
        # The checkout was clean at `before`, so this takes back only what was just applied.
        nosa_auto.git(live, "reset", "-q", "--hard", before)
        raise
    after = nosa_auto.git(live, "rev-parse", "HEAD").strip()
    files = [line for line in nosa_auto.git(live, "diff", "--name-only", before, after).splitlines() if line]
    entry = nosa_auto.Applied(task_id, exported.task.title, f"{FOLDER}/{task_id}", before, after,
                              now.isoformat(timespec="minutes"), str(backup), files)
    nosa_auto.AutoLedger(vault).add(entry)
    return entry


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - the commands wrap the tested functions
    import argparse
    import os

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name, fields in (("export", ("live", "vault", "work", "request")), ("write", ("work", "task_id")),
                         ("recheck", ("live", "vault", "work", "task_id")), ("approve", ("vault", "task_id", "sha")),
                         ("apply", ("live", "vault", "data", "work", "task_id"))):
        command = commands.add_parser(name)
        for field in fields:
            command.add_argument(field)
        if name == "write":
            command.add_argument("--model", default=os.environ.get("OLLAMA_MODEL") or "qwen3:8b")
    options = parser.parse_args(argv)
    paths = {name: Path(value).resolve() for name, value in vars(options).items()
             if name in ("live", "vault", "work", "data")}
    try:
        if options.command == "write":
            import claude_code
            command = claude_code.find()
            if not command:
                print("Skipped: Claude Code isn't installed for this account.")
                return 2
            report = write(paths["work"], options.task_id, nosa_selfcode.claude_writer(command, []))
            print(f"Wrote {options.task_id}: diff sha256 {report['diff_sha256']}, "
                  f"{sum(1 for v in report['verdicts'] if v[1])}/{len(report['verdicts'])} judges passed.")
            return 0
        if options.command == "approve":
            print(approve(paths["vault"], options.task_id, options.sha))
            return 0
        with nosa_lock.held(paths["vault"], "handoff"):
            if options.command == "export":
                done = export(paths["live"], paths["vault"], paths["work"], options.request)
                print(f"Exported {done.task.id} on base {done.base}. Next, as nosa-writer: "
                      f"python nosa_handoff.py write {paths['work']} {done.task.id}")
            elif options.command == "recheck":
                result = recheck(paths["live"], paths["vault"], paths["work"], options.task_id)
                print(("Passed" if result.passed else "Rejected") + f": {'; '.join(result.lines)}. Read "
                      f"{paths['vault'] / FOLDER / options.task_id / PROPOSAL_FILE}")
            else:
                entry = apply(paths["live"], paths["vault"], paths["data"], paths["work"], options.task_id)
                from nosa_live import request_restart
                request_restart(paths["vault"])
                print(f"Applied {entry.title}: {len(entry.files)} file(s), watched for {nosa_auto.WATCH_HOURS} h.")
    except (HandoffError, nosa_lock.Busy, RuntimeError, OSError) as exc:
        print(f"Stopped: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

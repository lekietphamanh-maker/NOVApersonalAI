"""NOSA auto mode, one run: find work, let Claude Code write it in a throwaway worktree of the live Nova, judge it
with every gate, and put what passes straight into the live Nova (nosa_auto), which then watches it for a day.

Work, in this order: what you sent from Faba's IWT, your requests.md lines, failure notes, security advisories, the
Reviewer's safe findings, then errors from Nova's log. In auto mode none of it waits for a yes: the gates decide.

Gates (all must pass, in order): off-limits, test lock, tests, UI, brain (nosa_judges), no new hosts (nosa_egress),
the sandbox (nosa_sandbox), and for work from someone else's repository the license gate (nosa_license).
A change that passes still stays a proposal when it is bigger than MAX_AUTO_LINES, when CHANGES_PER_DAY changes went
in today, or when auto mode is paused. A change that touches the HUD's server or pages marks a Shannon check as due.

    python nosa_autorun.py run <NOSA checkout> <live checkout> <vault> [--model qwen3:8b]
    python nosa_autorun.py watch <live checkout> <vault>
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import nosa_auto
import nosa_egress
import nosa_finder
import nosa_license
import nosa_policy
import nosa_sandbox
import nosa_selfcode
from nosa_budget import RunLedger
from nosa_finder import Work
from nosa_judges import Judge
from nosa_reviewer import LEDGER_FILE

TASKS_PER_RUN = 2
MAX_AUTO_LINES = 400
SOURCE_FOLDER = ".nosa_source"
SHANNON_DUE = "auto/shannon_due.json"
SHANNON_WORTHY = ("ui_server.py", "ui/", "phone_bridge.py", "local_tls.py", "cloud_relay.py", "nova_mcp.py")

Writer = Callable[[str, Path], str]
JudgeSet = Callable[[Work, Path | None], list[tuple[str, Judge]]]


# ---------- work ----------

def gather_work(vault: Path, data: Path, requirements: str, fetch: nosa_finder.Fetch | None,
                shared: Path | None = None, third_party: bool = False) -> list[Work]:
    """third_party (policy.json): IWT requests and security advisories count as work only when Keith turned it on."""
    selfcode = nosa_selfcode.gather(vault)
    owner = [Work(task) for task in selfcode if task.source == "owner"]
    others = [Work(task) for task in selfcode if task.source != "owner"]
    advisories: list[Work] = []
    if fetch is not None and third_party:
        try:
            advisories = nosa_finder.advisory_tasks(requirements, fetch)
        except Exception as exc:  # OSV down: the rest of the run goes on
            print(f"security advisories skipped: {exc}")
    iwt = nosa_finder.iwt_work(vault, shared) if third_party else []
    return iwt + owner + nosa_finder.failure_tasks(data) + advisories + others


def fetch_source(source: nosa_license.Source, target: Path) -> Path:
    """The source at its pinned commit, in a scratch folder (git hooks can't run: nothing is checked out by hooks)."""
    target.mkdir(parents=True, exist_ok=True)
    for args in (["init", "-q"], ["fetch", "-q", "--depth", "1", source.url, source.commit or "HEAD"],
                 ["-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD"]):
        done = subprocess.run(["git", "-C", str(target), *args], capture_output=True, text=True, timeout=600)
        if done.returncode != 0:
            raise RuntimeError(f"couldn't fetch {source.url}: {done.stderr.strip()[-200:]}")
    return target


def place_source(worktree: Path, source: nosa_license.Source, fetched: Path) -> str:
    """Gives the writer what the license allows, inside its worktree (git ignores the folder): the whole source when
    it may be copied, only its README when it's ideas only. Returns the line added to the task."""
    target = worktree / SOURCE_FOLDER
    if source.may_copy:
        shutil.copytree(fetched, target, ignore=shutil.ignore_patterns(".git"))
        return (f"\n\nThe source from {source.url} is in {SOURCE_FOLDER}/ ({source.rule()}). Put the line "
                f"'Adapted from {source.url} ({source.spdx})' at the top of each file that uses its code.")
    target.mkdir()
    readme = next((path for path in fetched.glob("README*") if path.is_file()), None)
    if readme:
        shutil.copy2(readme, target / readme.name)
    return (f"\n\nOnly the README of {source.url} is in {SOURCE_FOLDER}/ ({source.rule()}). Write Nova's own code "
            "from the idea; don't reproduce theirs.")


def ignore_source_folder(live: Path) -> None:
    exclude = live / ".git" / "info" / "exclude"
    text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    if SOURCE_FOLDER + "/" not in text.split():
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(text + ("" if text.endswith("\n") or not text else "\n") + SOURCE_FOLDER + "/\n", encoding="utf-8")


# ---------- one piece of work ----------

def diff_size(live: Path, branch: str) -> int:
    """Changed lines on the branch, counted by git: the proposal keeps only a shortened diff."""
    counts = nosa_auto.git(live, "diff", "--numstat", f"HEAD...{branch}").split("\n")
    return sum(int(added) + int(removed) for added, removed, *_ in (line.split("\t") for line in counts if line)
               if added.isdigit() and removed.isdigit())


def shannon_worthy(files: list[str]) -> bool:
    return any(name.startswith(prefix) if prefix.endswith("/") else name == prefix
               for name in files for prefix in SHANNON_WORTHY)


def mark_shannon_due(vault: Path, entry: nosa_auto.Applied) -> None:
    path = vault / SHANNON_DUE
    try:
        due = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        due = []
    due.append({"at": entry.applied_at, "change": entry.title, "files": entry.files})
    path.write_text(json.dumps(due[-20:], indent=1), encoding="utf-8")


def diff_sha256(live: Path, branch: str) -> str:
    """Names one exact change: what Keith reviews and, later, approves."""
    return hashlib.sha256(nosa_auto.git(live, "diff", "--binary", f"HEAD...{branch}").encode("utf-8")).hexdigest()


def install(work: Work, proposal: nosa_selfcode.Proposal, live: Path, vault: Path, data: Path, now: datetime,
            fetched: Path | None) -> str:
    """Puts a passed change into the live Nova, or says why it stays a proposal."""
    if nosa_policy.load(vault).approval_required:
        base = nosa_auto.git(live, "rev-parse", "HEAD").strip()
        return (f"waiting for your approval: diff sha256 {diff_sha256(live, proposal.branch)} on base {base} "
                f"(branch {proposal.branch})")
    size = diff_size(live, proposal.branch)
    if size > MAX_AUTO_LINES:
        return f"left as a proposal: {size} changed lines is over auto mode's {MAX_AUTO_LINES}"
    why_not = nosa_auto.may_apply(vault, now)
    if why_not:
        return f"left as a proposal: {why_not}"
    entry = nosa_auto.apply_change(live, proposal.branch, work.task.title, work.task.id, vault, data, now)
    if work.source and fetched and nosa_license.record_license(live, work.source, fetched):
        nosa_auto.git(live, "add", work.source.license_file())
        nosa_auto.git(live, "commit", "-q", "-m", f"NOSA: license for {work.source.url}")
        entry = nosa_auto.AutoLedger(vault).update(entry.id, after=nosa_auto.git(live, "rev-parse", "HEAD").strip(),
                                                   files=[*entry.files, work.source.license_file()])
    if shannon_worthy(entry.files):
        mark_shannon_due(vault, entry)
    return f"added to the live Nova ({len(entry.files)} file(s)); watched for {nosa_auto.WATCH_HOURS} h"


def attempt(work: Work, live: Path, vault: Path, data: Path, write: Writer, judges: JudgeSet, root: Path,
            now: datetime) -> tuple[nosa_selfcode.Proposal, str]:
    fetched: Path | None = None
    if work.source:
        fetched = fetch_source(work.source, Path(tempfile.mkdtemp(prefix="nosa-source-", dir=root)))

    def writer(text: str, folder: Path) -> str:
        extra = place_source(folder, work.source, fetched) if work.source and fetched else ""
        return write(text + extra, folder)

    proposal = nosa_selfcode.attempt(work.task, live, writer, judges(work, fetched), root, now)
    outcome = install(work, proposal, live, vault, data, now, fetched) if proposal.passed else "rejected by a gate"
    return proposal, outcome


# ---------- a run ----------

def _state(vault: Path) -> dict:
    try:
        state = json.loads((vault / nosa_auto.FOLDER / "state.json").read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(vault: Path, state: dict) -> None:
    path = vault / nosa_auto.FOLDER / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_text(json.dumps(state, indent=1), encoding="utf-8")
    partial.replace(path)


def _drop_from_iwt_queue(vault: Path, task_id: str) -> None:
    path = vault / nosa_finder.IWT_QUEUE
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    path.write_text(json.dumps([e for e in entries if not (isinstance(e, dict) and e.get("id") == task_id)], indent=1),
                    encoding="utf-8")


def run(live: Path, vault: Path, data: Path, write: Writer, judges: JudgeSet, now: datetime | None = None,
        fetch: nosa_finder.Fetch | None = None, alert: Callable[[str], None] = print,
        restart: Callable[[], None] | None = None, limit: int = TASKS_PER_RUN, only_iwt: bool = False,
        shared: Path | None = None) -> str:
    """One auto run. Returns a line for the log."""
    now = now or datetime.now()
    if not vault.is_dir():
        return f"Skipped: the Vault folder {vault} isn't there."
    if nosa_auto.git(live, "status", "--porcelain").strip():
        return "Skipped: the live checkout has uncommitted changes."
    policy = nosa_policy.load(vault)
    if only_iwt and not policy.third_party:
        return "Skipped: IWT is off (third_party is false in policy.json)."
    ignore_source_folder(live)
    proposals = vault / nosa_auto.FOLDER / "proposals"
    proposals.mkdir(parents=True, exist_ok=True)
    state = _state(vault)
    done = state.setdefault("done", {})
    requirements = (live / "requirements.txt").read_text(encoding="utf-8") if (live / "requirements.txt").exists() else ""
    work_list = [work for work in gather_work(vault, data, requirements, None if only_iwt else fetch, shared,
                                             policy.third_party)
                 if work.task.id not in done and (not only_iwt or work.task.source == "iwt")]
    budget = RunLedger(vault / LEDGER_FILE)
    lines: list[str] = []
    added = False
    with tempfile.TemporaryDirectory(prefix="nova-auto-", ignore_cleanup_errors=True) as scratch:
        for work in work_list[:limit]:
            verdict = budget.may_start("self_coding", now)
            if not verdict.ok:
                lines.append(f"stopped: {verdict.reason}")
                break
            started = time.monotonic()
            try:
                proposal, outcome = attempt(work, live, vault, data, write, judges, Path(scratch), now)
            except RuntimeError as exc:
                lines.append(f"{work.task.title}: couldn't start ({exc})")
                done[work.task.id] = {"at": now.isoformat(timespec="minutes"), "result": f"couldn't start: {exc}"}
                _save_state(vault, state)
                continue
            budget.record("self_coding", now, (time.monotonic() - started) / 60)
            name = f"{now:%Y%m%d-%H%M}-{work.task.id}.md"
            (proposals / name).write_text(proposal.markdown(now).replace(
                f"- Mode: {nosa_selfcode.MODE} (nothing merged)", f"- Mode: auto: {outcome}"), encoding="utf-8")
            done[work.task.id] = {"at": now.isoformat(timespec="minutes"), "result": outcome, "branch": proposal.branch}
            _save_state(vault, state)
            if work.task.source == "iwt":
                _drop_from_iwt_queue(vault, work.task.id)
            with open(vault / nosa_auto.FOLDER / "changelog.md", "a", encoding="utf-8") as changelog:
                changelog.write(f"- {now:%Y-%m-%d %H:%M} **{outcome}** {work.task.title} ({work.task.source}) "
                                f"-> proposals/{name}\n")
            if outcome.startswith("added"):
                added = True
                alert(f"Added to Nova: {work.task.title}. NOSA watches it for a day and takes it out if Nova gets worse.")
            lines.append(f"{work.task.title}: {outcome}")
    if added and restart:
        restart()
    return "Auto mode: " + ("; ".join(lines) or "nothing to do") + "."


def auto_judges(nosa_repo: Path, vault: Path, model: str) -> JudgeSet:  # pragma: no cover - the real, slow judges
    from nosa_judges import standard_judges

    def judges(work: Work, fetched: Path | None) -> list[tuple[str, Judge]]:
        gates = [*standard_judges(nosa_repo, vault, model), ("no new hosts", nosa_egress.new_hosts_judge(vault)),
                 ("sandbox", nosa_sandbox.sandbox_judge)]
        if work.source and fetched:
            gates.append(("license", nosa_license.license_judge(work.source, fetched)))
        return gates
    return judges


def osv_fetch(url: str, body: dict | None) -> dict:  # pragma: no cover - network
    from urllib.request import Request, urlopen
    data = json.dumps(body).encode() if body is not None else None
    request = Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs Claude Code, git, Docker and Ollama
    import argparse

    import nosa_lock

    parser = argparse.ArgumentParser(description="NOSA auto mode.")
    parser.add_argument("command", choices=("run", "watch", "iwt"))
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--model", default="qwen3:8b")
    options = parser.parse_args(argv)
    vault = options.paths[-1].resolve()
    try:
        with nosa_lock.held(vault, f"auto {options.command}"):
            return _main(options)
    except nosa_lock.Busy as exc:
        print(f"Skipped: {exc}.")
        return 2


def _main(options) -> int:  # pragma: no cover - part of main  # noqa: ANN001
    import claude_code
    import nosa_alerts
    from data_folder import data_dir
    from nosa_live import request_restart

    data = data_dir()
    shared = nosa_finder.shared_folder(data)
    if options.command == "watch":
        live, vault = (path.resolve() for path in options.paths)
        alert = nosa_alerts.phone_alert(data)
        for line in nosa_auto.watch(live, vault, data, alert=alert, restart=lambda: request_restart(vault)):
            print(line)
        _publish(vault, data, shared)
        return 0
    nosa_repo, live, vault = (path.resolve() for path in options.paths)
    command = claude_code.find()
    if not command:
        print("Skipped: Claude Code isn't installed on this PC.")
        return 2
    try:
        writer = nosa_selfcode.claude_writer(command, nosa_selfcode.private_folders(vault, data, live))
    except RuntimeError as exc:
        print(f"Skipped: {exc}")
        return 2
    line = run(live, vault, data, writer, auto_judges(nosa_repo, vault, options.model),
               fetch=osv_fetch, alert=nosa_alerts.phone_alert(data), restart=lambda: request_restart(vault),
               only_iwt=options.command == "iwt", shared=shared)
    print(line)
    _publish(vault, data, shared)
    return 2 if line.startswith("Skipped") else 0


def _publish(vault: Path, data: Path, shared: Path | None) -> None:  # pragma: no cover - part of main
    """Lets the owner's other PC show this PC's changes in its Changes tab."""
    if shared is None:
        return
    import nova_changes
    from pc_sync import this_pc
    try:
        nova_changes.publish(vault, data, shared, this_pc())
    except OSError as exc:
        print(f"couldn't share the Changes timeline: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())

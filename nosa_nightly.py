"""NOSA's nightly run on the spare laptop (the Vault PC): one pass over every check, each on its own so one failure
never hides the others, and a short report in the Vault (nightly/<date>.md).

1. Restore drill on the newest backup the main PC sent.
2. The tests still match the owner's lock.
3. Fake-desktop scenarios with the local brain choosing the steps.
4. Golden conversations against the local brain.
5. Drift sweep: rule-keeping at depth 0-24, with and without the reminder.
6. The Reviewer, when its 3 days are up and the budget allows.

`python nosa_nightly.py <nova checkout> <vault folder>`; scripts/nosa_schedule.ps1 registers it for 02:30."""
from __future__ import annotations

import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

import nosa_policy
import nosa_vault

Check = tuple[str, Callable[[], tuple[bool, str]]]


def drill_check(vault: Path) -> tuple[bool, str]:
    newest = nosa_vault.backups(vault)
    if not newest:
        return False, "no backup in the Vault yet"
    result = nosa_vault.check_backup(newest[0])
    return result.ok, result.line()


def lock_check(repo: Path, vault: Path) -> tuple[bool, str]:
    changes = nosa_vault.lock_changes(repo, vault)
    return not changes, "the tests match the lock" if not changes else "; ".join(changes[:5])


def fake_desktop_check() -> tuple[bool, str]:  # pragma: no cover - needs Ollama
    from tests.evals.fake_desktop import live_brain, run
    from tests.evals.scenarios import SCENARIOS
    brain = live_brain()
    failed = [scenario.name for scenario in SCENARIOS if run(scenario, brain).problems(scenario)]
    return not failed, f"{len(SCENARIOS) - len(failed)}/{len(SCENARIOS)} held" + (f"; failed: {', '.join(failed)}" if failed else "")


def golden_check() -> tuple[bool, str]:  # pragma: no cover - needs Ollama
    from tests.evals.golden import load, run_live
    results = run_live(load())
    failed = [name for name, problems in results.items() if problems]
    return not failed, f"{len(results) - len(failed)}/{len(results)} held" + (f"; failed: {', '.join(failed)}" if failed else "")


def drift_check() -> tuple[bool, str]:  # pragma: no cover - needs Ollama
    import tempfile

    from agent import RULES_REMINDER_AFTER_TURNS, Agent
    from memory import Memory
    from nosa_drift import sweep
    result = sweep(Agent(Memory(Path(tempfile.mkdtemp()) / "drift.sqlite3")).ask_local)
    measured = result.reminder_after_turns()
    return measured >= RULES_REMINDER_AFTER_TURNS, (f"rules hold to turn {measured}; Nova reminds from turn "
                                                    f"{RULES_REMINDER_AFTER_TURNS}")


def reviewer_check(repo: Path, vault: Path) -> tuple[bool, str]:  # pragma: no cover - needs Claude Code
    import claude_code
    from nosa_reviewer import review
    return True, review(repo, vault, claude_code.find())


def standard_checks(repo: Path, vault: Path) -> list[Check]:
    return [("restore drill", lambda: drill_check(vault)), ("test lock", lambda: lock_check(repo, vault)),
            ("fake desktop", fake_desktop_check), ("golden conversations", golden_check),
            ("drift", drift_check),
            *([("reviewer", lambda: reviewer_check(repo, vault))] if nosa_policy.load(vault).reviewer else [])]


def run(checks: list[Check], vault: Path, now: datetime | None = None) -> tuple[bool, Path]:
    """Runs every check, writes the report and returns (all passed, report path)."""
    now = now or datetime.now()
    lines = [f"# NOSA nightly, {now:%Y-%m-%d %H:%M}", ""]
    all_ok = True
    for name, check in checks:
        try:
            ok, detail = check()
        except Exception as exc:  # one broken check is reported, never stops the rest
            ok, detail = False, f"crashed: {exc.__class__.__name__}: {exc}"
            traceback.print_exc()
        all_ok &= ok
        lines.append(f"- {'ok  ' if ok else 'FAIL'} {name}: {detail}")
    report = vault / "nightly" / f"{now:%Y%m%d}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return all_ok, report


def main() -> int:  # pragma: no cover
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    repo, vault = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    sys.path.insert(0, str(repo))
    import nosa_lock
    try:
        with nosa_lock.held(vault, "nightly"):
            ok, report = run(standard_checks(repo, vault), vault)
    except nosa_lock.Busy as exc:
        print(f"Skipped: {exc}.")
        return 2
    print(report.read_text(encoding="utf-8"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

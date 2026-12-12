"""NOSA self-coding, proposal mode: tasks in order, tainted ones wait for a yes, each change on its own branch in a
throwaway worktree, judged, written up in the Vault, kept only if it passed, never merged. Real git; Claude Code and
the slow judges are stood in for."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

import nosa_judges
import nosa_selfcode

NOW = datetime(2026, 12, 11, 3, 30)
LOG = """2026-12-10 09:00:01,000 INFO started
2026-12-10 09:05:00,000 ERROR tool weather failed
Traceback (most recent call last):
  File "weather.py", line 40, in fetch
KeyError: 'temp'
2026-12-10 09:06:00,000 INFO fine again
2026-12-10 10:00:00,000 ERROR tool weather failed
2026-12-10 11:00:00,000 ERROR the HUD lost its socket
"""


def git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout


def make_repo() -> Path:
    repo = Path(tempfile.mkdtemp())
    git(repo, "init", "-q", "-b", "main")
    (repo / "music.py").write_text("VOLUME = 5\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_music.py").write_text("assert True\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "start")
    return repo


def make_vault(requests: str = "- Make the volume step 10\n") -> Path:
    vault = Path(tempfile.mkdtemp())
    (vault / "selfcoding").mkdir()
    (vault / "selfcoding" / "requests.md").write_text(requests, encoding="utf-8")
    return vault


def writer_that(edit: dict[str, str]):  # noqa: ANN201
    def write(text: str, folder: Path) -> str:
        assert text.startswith(nosa_selfcode.INSTRUCTIONS)
        for name, content in edit.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(content, encoding="utf-8")
        return "Changed the step.\nYou asked."
    return write


PASS = [("fake", lambda _folder, _changed: (True, "fine"))]


class TaskTests(unittest.TestCase):
    def test_errors_are_the_newest_distinct_ones_with_their_tracebacks(self) -> None:
        errors = nosa_selfcode.log_errors(LOG)
        self.assertEqual([error.splitlines()[0] for error in errors], ["the HUD lost its socket", "tool weather failed"])
        self.assertEqual(errors[1], "tool weather failed")  # the newest copy, which had no traceback

    def test_sources_in_order_and_tainted_ones_wait_until_approved(self) -> None:
        vault = make_vault()
        (vault / "reviews").mkdir()
        (vault / "reviews" / "review-20261210.json").write_text(json.dumps([
            {"file": "music.py", "line": 1, "finding": "magic number", "fix": "name it", "safe_fix": True},
            {"file": "agent.py", "line": 9, "finding": "design question", "fix": "", "safe_fix": False}]), encoding="utf-8")
        with zipfile.ZipFile(vault / "nova-20261210-090000.zip", "w") as archive:
            archive.writestr("nova.log", LOG)
        tasks = nosa_selfcode.gather(vault)
        self.assertEqual([task.source for task in tasks], ["owner", "reviewer", "log", "log"])
        self.assertTrue(all(task.tainted for task in tasks if task.source == "log"))
        ready, waiting = nosa_selfcode.sort_out(tasks, {tasks[0].id: {}}, {tasks[2].id})
        self.assertEqual([task.source for task in ready], ["reviewer", "log"])
        self.assertEqual([task.id for task in waiting], [tasks[3].id])


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo, self.vault, self.root = make_repo(), make_vault(), Path(tempfile.mkdtemp())

    def run_once(self, write, judges) -> str:  # noqa: ANN001
        return nosa_selfcode.run(self.repo, self.vault, write, judges, now=NOW, root=self.root)

    def proposal(self) -> str:
        return next((self.vault / "selfcoding" / "proposals").glob("*.md")).read_text(encoding="utf-8")

    def test_a_good_change_becomes_a_proposal_on_its_own_branch_and_nothing_is_merged(self) -> None:
        line = self.run_once(writer_that({"music.py": "VOLUME = 10\n"}), PASS)
        self.assertEqual(line, "Self-coding (proposal mode): ready for review: Make the volume step 10.")
        branch = git(self.repo, "branch", "--list", "nova-fix/*").strip()
        self.assertTrue(branch.startswith("nova-fix/20261211-"))
        self.assertEqual(git(self.repo, "show", f"{branch}:music.py"), "VOLUME = 10\n")
        self.assertEqual((self.repo / "music.py").read_text(encoding="utf-8"), "VOLUME = 5\n", "main is untouched")
        self.assertEqual(list(self.root.iterdir()), [], "the worktree is gone")
        text = self.proposal()
        self.assertIn("# READY FOR YOUR REVIEW: Make the volume step 10", text)
        self.assertIn("+VOLUME = 10", text)
        self.assertIn("ready for review", (self.vault / "selfcoding" / "changelog.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_once(writer_that({}), PASS), "Self-coding (proposal mode): nothing to do.")

    def test_touching_the_tests_is_rejected_and_the_branch_is_kept_for_the_owner(self) -> None:
        judges = [("off-limits", nosa_judges.off_limits_judge(self.repo)), *PASS]
        line = self.run_once(writer_that({"tests/test_music.py": "assert 1\n", "music.py": "VOLUME = 10\n"}), judges)
        self.assertIn("rejected", line)
        branch = git(self.repo, "branch", "--list", "nova-fix/*").strip()
        self.assertTrue(branch.startswith("nova-fix/"), "Nova never deletes a branch")
        self.assertIn("rejected", git(self.repo, "log", "-1", "--format=%s", branch))
        self.assertEqual(git(self.repo, "show", f"{branch}:tests/test_music.py"), "assert 1\n")
        self.assertEqual((self.repo / "tests" / "test_music.py").read_text(encoding="utf-8"), "assert True\n")
        text = self.proposal()
        self.assertIn(f"delete it with: git branch -D {branch}", text)
        self.assertIn("FAIL off-limits: off-limits file: tests/test_music.py", text)
        self.assertIn("not run fake: an earlier judge failed", text)

    def test_no_change_is_rejected_and_makes_no_branch(self) -> None:
        self.assertIn("rejected", self.run_once(writer_that({}), PASS))
        self.assertIn("FAIL change: Claude Code changed nothing", self.proposal())
        self.assertEqual(git(self.repo, "branch", "--list", "nova-fix/*").strip(), "")

    def test_judges_see_the_change_before_anything_is_committed(self) -> None:
        seen = []

        def judge(folder: Path, changed: list[str]) -> tuple[bool, str]:
            seen.append((git(folder, "log", "--format=%s").splitlines(), changed))
            return True, "fine"
        self.run_once(writer_that({"music.py": "VOLUME = 10\n"}), [("look", judge)])
        self.assertEqual(seen, [(["start"], ["music.py"])])

    def test_a_git_hook_the_writer_planted_never_runs(self) -> None:
        marker = self.root.parent / f"hook-ran-{self.root.name}"
        hook = self.repo / ".git" / "hooks" / "pre-commit"

        def write(_text: str, folder: Path) -> str:
            hook.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
            hook.chmod(0o755)
            (folder / "music.py").write_text("VOLUME = 10\n", encoding="utf-8")
            return "done"
        self.run_once(write, PASS)
        self.assertFalse(marker.exists())

    def test_missing_vault_dirty_checkout_and_spent_budget_stop_it(self) -> None:
        self.assertIn("isn't there (is the drive plugged in?)",
                      nosa_selfcode.run(self.repo, self.vault / "gone", writer_that({}), PASS, now=NOW, root=self.root))
        (self.repo / "music.py").write_text("VOLUME = 7\n", encoding="utf-8")
        self.assertIn("uncommitted changes", self.run_once(writer_that({}), PASS))
        git(self.repo, "checkout", "-q", "music.py")
        ledger = self.vault / "nosa_runs.jsonl"
        ledger.write_text("".join(json.dumps({"job": "self_coding", "started": NOW.isoformat(), "minutes": 30, "cents": 0}) + "\n"
                                  for _ in range(6)), encoding="utf-8")
        self.assertIn("stopped:", self.run_once(writer_that({"music.py": "VOLUME = 10\n"}), PASS))

    def test_tainted_tasks_are_listed_for_the_owner(self) -> None:
        (self.vault / "selfcoding" / "requests.md").write_text("", encoding="utf-8")
        with zipfile.ZipFile(self.vault / "nova-20261210-090000.zip", "w") as archive:
            archive.writestr("nova.log", LOG)
        line = self.run_once(writer_that({}), PASS)
        self.assertEqual(line, "Self-coding (proposal mode): nothing to do. 2 tainted task(s) wait for your yes.")
        waiting = (self.vault / "selfcoding" / "waiting.md").read_text(encoding="utf-8")
        self.assertIn("the HUD lost its socket", waiting)


if __name__ == "__main__":
    unittest.main()

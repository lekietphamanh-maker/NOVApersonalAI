"""NOSA auto mode's core: a judged branch goes into the live checkout after a data backup, comes out again as a
revert of exactly its commits, and everything stops when the kill switch is set or a rollback can't be done cleanly.
Real git in temporary folders."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import nosa_auto

NOW = datetime(2026, 12, 14, 3, 30)


def git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True).stdout


def make_live() -> Path:
    live = Path(tempfile.mkdtemp())
    git(live, "init", "-q", "-b", "main")
    (live / "music.py").write_text("VOLUME = 5\nSTEP = 1\n", encoding="utf-8")
    git(live, "add", "-A")
    git(live, "commit", "-q", "-m", "start")
    return live


def make_branch(live: Path, name: str, file: str, content: str) -> None:
    git(live, "branch", name)
    worktree = Path(tempfile.mkdtemp()) / "w"
    git(live, "worktree", "add", "-q", str(worktree), name)
    (worktree / file).write_text(content, encoding="utf-8")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", f"change {name}")
    git(live, "worktree", "remove", "--force", str(worktree))


def make_data() -> Path:
    data = Path(tempfile.mkdtemp())
    (data / "memory.json").write_text("{}", encoding="utf-8")
    return data


class ApplyAndRollBackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.live, self.vault, self.data = make_live(), Path(tempfile.mkdtemp()), make_data()

    def test_a_change_goes_in_after_a_backup_and_is_watched(self) -> None:
        make_branch(self.live, "nova-fix/a", "music.py", "VOLUME = 10\nSTEP = 1\n")
        entry = nosa_auto.apply_change(self.live, "nova-fix/a", "louder", "a1", self.vault, self.data, NOW)
        self.assertEqual("VOLUME = 10\nSTEP = 1\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertEqual(["music.py"], entry.files)
        self.assertTrue(Path(entry.backup).is_file())
        self.assertEqual([entry], nosa_auto.AutoLedger(self.vault).watching())

    def test_a_rollback_reverts_only_that_change_and_keeps_later_ones(self) -> None:
        make_branch(self.live, "nova-fix/a", "music.py", "VOLUME = 10\nSTEP = 1\n")
        first = nosa_auto.apply_change(self.live, "nova-fix/a", "louder", "a1", self.vault, self.data, NOW)
        make_branch(self.live, "nova-fix/b", "notes.py", "SIZE = 3\n")
        nosa_auto.apply_change(self.live, "nova-fix/b", "notes", "b1", self.vault, self.data, NOW)
        back = nosa_auto.roll_back(self.live, first, self.vault, "errors doubled")
        self.assertEqual(nosa_auto.ROLLED_BACK, back.state)
        self.assertEqual("VOLUME = 5\nSTEP = 1\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertTrue((self.live / "notes.py").is_file())
        self.assertIn("Revert", git(self.live, "log", "-1", "--format=%s"))
        self.assertEqual("", nosa_auto.paused(self.vault))

    def test_a_rollback_that_conflicts_is_left_undone_and_pauses_auto_mode(self) -> None:
        make_branch(self.live, "nova-fix/a", "music.py", "VOLUME = 10\nSTEP = 1\n")
        first = nosa_auto.apply_change(self.live, "nova-fix/a", "louder", "a1", self.vault, self.data, NOW)
        make_branch(self.live, "nova-fix/b", "music.py", "VOLUME = 11\nSTEP = 1\n")
        nosa_auto.apply_change(self.live, "nova-fix/b", "even louder", "b1", self.vault, self.data, NOW)
        back = nosa_auto.roll_back(self.live, first, self.vault, "errors doubled")
        self.assertEqual(nosa_auto.STUCK, back.state)
        self.assertEqual("", git(self.live, "status", "--porcelain"))
        self.assertEqual("VOLUME = 11\nSTEP = 1\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertIn("needs you", nosa_auto.paused(self.vault))

    def test_a_dirty_live_checkout_or_a_stale_branch_is_refused_without_changing_anything(self) -> None:
        make_branch(self.live, "nova-fix/a", "music.py", "VOLUME = 10\nSTEP = 1\n")
        (self.live / "music.py").write_text("edited by hand\n", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "uncommitted"):
            nosa_auto.apply_change(self.live, "nova-fix/a", "louder", "a1", self.vault, self.data, NOW)
        git(self.live, "checkout", "-q", "--", "music.py")
        (self.live / "other.py").write_text("X = 1\n", encoding="utf-8")
        git(self.live, "add", "-A")
        git(self.live, "commit", "-qm", "moved on")
        with self.assertRaisesRegex(RuntimeError, "wasn't made from"):
            nosa_auto.apply_change(self.live, "nova-fix/a", "louder", "a1", self.vault, self.data, NOW)
        self.assertEqual([], nosa_auto.AutoLedger(self.vault).entries())

    def test_a_hook_in_the_live_checkout_never_runs(self) -> None:
        hook = self.live / ".git" / "hooks" / "post-merge"
        hook.write_text("#!/bin/sh\ntouch \"$(git rev-parse --show-toplevel)/HOOK_RAN\"\n", encoding="utf-8")
        hook.chmod(0o755)
        make_branch(self.live, "nova-fix/a", "music.py", "VOLUME = 10\nSTEP = 1\n")
        nosa_auto.apply_change(self.live, "nova-fix/a", "louder", "a1", self.vault, self.data, NOW)
        self.assertFalse((self.live / "HOOK_RAN").exists())


class LimitTests(unittest.TestCase):
    def test_the_kill_switch_and_the_daily_cap_stop_new_changes(self) -> None:
        live, vault, data = make_live(), Path(tempfile.mkdtemp()), make_data()
        self.assertEqual("", nosa_auto.may_apply(vault, NOW))
        nosa_auto.main(["stop", str(vault)])
        self.assertIn("stopped by you", nosa_auto.may_apply(vault, NOW))
        nosa_auto.main(["resume", str(vault)])
        for number in range(nosa_auto.CHANGES_PER_DAY):
            make_branch(live, f"nova-fix/{number}", f"f{number}.py", "X = 1\n")
            nosa_auto.apply_change(live, f"nova-fix/{number}", "x", str(number), vault, data, NOW)
        self.assertIn("today already", nosa_auto.may_apply(vault, NOW))
        self.assertEqual("", nosa_auto.may_apply(vault, NOW + timedelta(days=1)))

    def test_the_watch_lasts_a_day(self) -> None:
        entry = nosa_auto.Applied("a", "t", "b", "x", "y", NOW.isoformat(timespec="minutes"), "")
        self.assertFalse(nosa_auto.watch_over(entry, NOW + timedelta(hours=23)))
        self.assertTrue(nosa_auto.watch_over(entry, NOW + timedelta(hours=24)))


if __name__ == "__main__":
    unittest.main()

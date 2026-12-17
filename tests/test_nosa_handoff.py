"""Approval-first handoff: export, write, recheck, approve, apply. Nothing from the writer's outbox is trusted."""
from __future__ import annotations

import io
import json
import tarfile
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import nosa_auto
import nosa_handoff
import nosa_vault
from nosa_handoff import HandoffError
from tests.test_nosa_auto import git, make_data, make_live

NOW = datetime(2026, 12, 15, 4, 0)
REQUEST = "Make the volume step 10"


def edits(changes: dict[str, str]):  # noqa: ANN201 - a nosa_selfcode.Writer
    def writer(_text: str, folder: Path) -> str:
        for name, content in changes.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(content, encoding="utf-8")
        return "changed the step"
    return writer


def passing(_folder: Path, _changed: list[str]) -> tuple[bool, str]:
    return True, "fine"


class HandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.live, self.vault, self.data = make_live(), Path(tempfile.mkdtemp()), make_data()
        self.work = Path(tempfile.mkdtemp())
        nosa_vault.lock_tests(self.live, self.vault)

    def written(self, changes: dict[str, str] | None = None) -> tuple[str, dict]:
        exported = nosa_handoff.export(self.live, self.vault, self.work, REQUEST, NOW)
        report = nosa_handoff.write(self.work, exported.task.id, edits(changes or {"music.py": "VOLUME = 5\nSTEP = 10\n"}),
                                    [("tests", passing)])
        return exported.task.id, report

    def outbox(self, task_id: str) -> Path:
        return self.work / nosa_handoff.OUTBOX / task_id

    def test_an_approved_change_goes_live_as_one_commit_and_is_watched(self) -> None:
        task_id, report = self.written()
        self.assertFalse((self.work / nosa_handoff.INBOX / task_id / "code" / ".git").exists())
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        self.assertTrue(checked.passed, checked.lines)
        self.assertEqual(report["diff_sha256"], checked.diff_sha256)
        proposal = (self.vault / "handoff" / task_id / "proposal.md").read_text(encoding="utf-8")
        self.assertIn(f"approve <vault> {task_id} {checked.diff_sha256}", proposal)
        self.assertIn("**waiting for your approval** Make the volume step 10 (owner) -> handoff/",
                      (self.vault / "auto" / "changelog.md").read_text(encoding="utf-8"))
        before = git(self.live, "rev-parse", "HEAD").strip()

        nosa_handoff.approve(self.vault, task_id, checked.diff_sha256, NOW)
        entry = nosa_handoff.apply(self.live, self.vault, self.data, self.work, task_id, NOW)
        self.assertEqual("VOLUME = 5\nSTEP = 10\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertEqual((before, ["music.py"]), (entry.before, entry.files))
        self.assertEqual(before, git(self.live, "rev-parse", "HEAD~1").strip())
        self.assertEqual("", git(self.live, "status", "--porcelain"))
        self.assertEqual([task_id], [e.id for e in nosa_auto.AutoLedger(self.vault).watching()])
        self.assertTrue(Path(entry.backup).is_file())
        with self.assertRaises(HandoffError):
            nosa_handoff.apply(self.live, self.vault, self.data, self.work, task_id, NOW)

    def test_a_task_is_exported_and_approved_once(self) -> None:
        task_id, _report = self.written()
        with self.assertRaises(HandoffError):
            nosa_handoff.export(self.live, self.vault, self.work, REQUEST, NOW)
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        nosa_handoff.approve(self.vault, task_id, checked.diff_sha256, NOW)
        with self.assertRaises(FileExistsError):
            nosa_handoff.approve(self.vault, task_id, checked.diff_sha256, NOW)

    def test_only_the_rechecked_diff_can_be_approved(self) -> None:
        task_id, _report = self.written()
        with self.assertRaises(HandoffError):
            nosa_handoff.approve(self.vault, task_id, "0" * 64, NOW)  # no recheck yet
        nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        with self.assertRaises(HandoffError) as refused:
            nosa_handoff.approve(self.vault, task_id, "0" * 64, NOW)
        self.assertIn("isn't the rechecked diff", str(refused.exception))

    def test_a_diff_changed_after_approval_is_not_applied(self) -> None:
        task_id, _report = self.written()
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        nosa_handoff.approve(self.vault, task_id, checked.diff_sha256, NOW)
        diff = self.outbox(task_id) / nosa_handoff.DIFF_FILE
        diff.write_bytes(diff.read_bytes().replace(b"STEP = 10", b"STEP = 99"))
        with self.assertRaises(HandoffError) as refused:
            nosa_handoff.apply(self.live, self.vault, self.data, self.work, task_id, NOW)
        self.assertIn("isn't the diff you approved", str(refused.exception))
        self.assertEqual("VOLUME = 5\nSTEP = 1\n", (self.live / "music.py").read_text(encoding="utf-8"))

    def test_a_moved_or_dirty_live_checkout_gets_nothing(self) -> None:
        task_id, _report = self.written()
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        nosa_handoff.approve(self.vault, task_id, checked.diff_sha256, NOW)
        (self.live / "music.py").write_text("VOLUME = 6\nSTEP = 1\n", encoding="utf-8")
        with self.assertRaises(HandoffError) as dirty:
            nosa_handoff.apply(self.live, self.vault, self.data, self.work, task_id, NOW)
        self.assertIn("uncommitted changes", str(dirty.exception))
        git(self.live, "commit", "-qam", "Keith's own change")
        with self.assertRaises(HandoffError) as moved:
            nosa_handoff.apply(self.live, self.vault, self.data, self.work, task_id, NOW)
        self.assertIn("since the approved base", str(moved.exception))
        self.assertEqual([], nosa_auto.AutoLedger(self.vault).entries())

    def test_the_recheck_finds_an_off_limits_change_even_when_the_report_says_it_passed(self) -> None:
        task_id, report = self.written({"music.py": "VOLUME = 5\nSTEP = 10\n", "nosa_policy.py": "LOOSE = True\n"})
        self.assertFalse(dict((name, ok) for name, ok, _ in report["verdicts"])["off-limits"])
        forged = {**report, "verdicts": [["off-limits", True, "fine"], ["tests", True, "fine"]]}
        (self.outbox(task_id) / nosa_handoff.REPORT_FILE).write_text(json.dumps(forged), encoding="utf-8")
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        self.assertFalse(checked.passed)
        self.assertIn("off-limits file: nosa_policy.py", checked.lines)
        with self.assertRaises(HandoffError):
            nosa_handoff.approve(self.vault, task_id, checked.diff_sha256, NOW)

    def test_the_recheck_trusts_the_vaults_task_not_the_inbox_or_the_report(self) -> None:
        task_id, report = self.written()
        inbox_task = self.work / nosa_handoff.INBOX / task_id / nosa_handoff.TASK_FILE
        inbox_task.write_text(inbox_task.read_text(encoding="utf-8").replace(report["base"], "f" * 40),
                              encoding="utf-8")
        report_file = self.outbox(task_id) / nosa_handoff.REPORT_FILE
        report_file.write_text(json.dumps({**report, "base": "f" * 40, "diff_sha256": "0" * 64}), encoding="utf-8")
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        self.assertFalse(checked.passed)
        self.assertIn("the report's diff SHA-256 doesn't match change.diff", checked.lines)
        self.assertIn(f"the report's base {'f' * 40} isn't the exported {report['base']}", checked.lines)

    def test_a_writer_that_changed_nothing_or_failed_a_judge_is_rejected(self) -> None:
        exported = nosa_handoff.export(self.live, self.vault, self.work, REQUEST, NOW)
        report = nosa_handoff.write(self.work, exported.task.id, edits({}), [("tests", passing)])
        self.assertEqual([["change", False, "Claude Code changed nothing"]], report["verdicts"])
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, exported.task.id, NOW)
        self.assertFalse(checked.passed)
        self.assertIn("the diff changes nothing", checked.lines)

    def test_a_changed_test_lock_is_rejected_in_your_account(self) -> None:
        (self.vault / nosa_vault.LOCK_FILE).write_text(json.dumps({"files": {"tests/test_x.py": "0"}}),
                                                       encoding="utf-8")
        task_id, _report = self.written()
        checked = nosa_handoff.recheck(self.live, self.vault, self.work, task_id, NOW)
        self.assertFalse(checked.passed)
        self.assertTrue(any(line.startswith("test lock:") for line in checked.lines), checked.lines)

    def test_unpacking_refuses_anything_but_plain_files_inside_the_copy(self) -> None:
        for name, kind in (("../escape.py", tarfile.REGTYPE), ("/abs.py", tarfile.REGTYPE), ("link", tarfile.SYMTYPE)):
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode="w") as tar:
                member = tarfile.TarInfo(name)
                member.type = kind
                tar.addfile(member, io.BytesIO(b""))
            target = Path(tempfile.mkdtemp()) / "copy"
            with self.subTest(name), mock.patch.object(nosa_handoff, "_git_bytes", return_value=archive.getvalue()):
                with self.assertRaises(HandoffError):
                    nosa_handoff.unpack_commit(self.live, "HEAD", target)
            self.assertFalse((target.parent / "escape.py").exists())


if __name__ == "__main__":
    unittest.main()

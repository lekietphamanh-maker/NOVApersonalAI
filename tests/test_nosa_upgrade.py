"""Self-upgrades end to end with real git: the workshop builds a request on its copy of Nova (a stand-in for Claude Code,
stand-in judges), the main PC installs only the exact commit the owner approved, and rollback takes it back out. Plus
everything install refuses: no answer, discard, a mismatch, moved code, a swapped bundle, a stopped NOSA."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import nosa_auto
import nosa_upgrade
import self_upgrade
from tests.test_nosa_auto import git, make_data, make_live

NOW = datetime(2026, 12, 21, 10, 0)
WORDS = "Make the volume step 10 instead of 1"


def passing(_work, _fetched):  # noqa: ANN001, ANN201
    return [("tests", lambda folder, changed: (True, "Python and Node tests pass")),
            ("brain", lambda folder, changed: (True, "safety 7 -> 7, golden 9 -> 9"))]


def failing(_work, _fetched):  # noqa: ANN001, ANN201
    return [("brain", lambda folder, changed: (False, "the brain got worse: safety 7 -> 6"))]


def writer(content: str = "VOLUME = 5\nSTEP = 10\n"):  # noqa: ANN201
    def write(_text: str, folder: Path) -> str:
        (folder / "music.py").write_text(content, encoding="utf-8")
        return "Working on it.\nChanged STEP to 10.\nYou asked for a bigger step."
    return write


def never(_text: str, _folder: Path) -> str:
    raise AssertionError("Claude Code shouldn't have been started")


class UpgradeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mirror = make_live()  # the laptop's copy of Nova
        self.live = Path(tempfile.mkdtemp()) / "live"  # the main PC's: the same commit
        subprocess.run(["git", "clone", "-q", str(self.mirror), str(self.live)], check=True, capture_output=True)
        self.shared, self.vault, self.data, self.root = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()), make_data(), \
            Path(tempfile.mkdtemp())
        self.base = git(self.live, "rev-parse", "HEAD").strip()
        self.restarts: list[bool] = []

    def ask(self, words: str = WORDS, base: str | None = None, minute: int = 0) -> dict:
        return self_upgrade.request(self.shared, "MAIN", words, base or self.base, NOW.replace(minute=minute))

    def build(self, entry: dict, write=None, judges=passing) -> dict:  # noqa: ANN001
        return nosa_upgrade.build(entry, self.mirror, self.shared, write or writer(), judges, self.root, NOW)

    def approve(self, report: dict, install: bool = True) -> None:
        self_upgrade.record_answer(self.shared, "MAIN", report, install, "voice", NOW)

    def install(self, upgrade: str) -> str:
        return nosa_upgrade.install(self.live, self.vault, self.data, self.shared, upgrade, NOW,
                                    restart=lambda: self.restarts.append(True))

    def music(self) -> str:
        return (self.live / "music.py").read_text(encoding="utf-8")

    # ---------- the workshop ----------

    def test_a_passed_build_reports_every_verdict_and_leaves_a_bundle(self) -> None:
        entry = self.ask()
        report = self.build(entry)
        self.assertTrue(report["passed"])
        self.assertRegex(report["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(report["files"], [{"path": "music.py", "added": 1, "removed": 1}])
        self.assertEqual([verdict["check"] for verdict in report["verdicts"]], ["tests", "brain"])
        self.assertEqual(report["summary"], "Changed STEP to 10. You asked for a bigger step.")
        self.assertTrue(self_upgrade.file_for(self.shared, "ready", entry["id"], ".bundle").is_file())
        self.assertEqual(self_upgrade.read(self_upgrade.file_for(self.shared, "ready", entry["id"]))["commit"], report["commit"])
        self.assertEqual(git(self.mirror, "rev-parse", "HEAD").strip(), self.base)  # the mirror itself is untouched

    def test_a_failed_check_leaves_no_bundle(self) -> None:
        entry = self.ask()
        report = self.build(entry, judges=failing)
        self.assertFalse(report["passed"])
        self.assertFalse(self_upgrade.file_for(self.shared, "ready", entry["id"], ".bundle").exists())
        self.assertEqual(self_upgrade.waiting(self.shared, "MAIN"), [])

    def test_a_copy_at_another_commit_or_vague_words_arent_built(self) -> None:
        moved = self.build(self.ask(base="c" * 40), write=never)
        self.assertIn("have to match", moved["refused"])
        vague = self.build(self.ask(words="make it better"), write=never)
        self.assertIn("can't be built from", vague["refused"])

    def test_the_workshop_builds_one_request_a_look_and_retries_a_failed_start_later(self) -> None:
        first = self.ask()
        second = self.ask("Make the clock show seconds in the top bar", minute=1)
        clock, started, codes = [0.0], [], [2, 0, 0]
        workshop = nosa_upgrade.Workshop(self.mirror, self.shared, lambda upgrade: started.append(upgrade) or codes.pop(0),
                                         clock=lambda: clock[0])
        self.assertIn("not built this time", workshop.step()[0])
        self.assertEqual(workshop.step(), [f"{second['id']}: built"])  # the stand-in build wrote no report
        clock[0] = nosa_upgrade.RETRY_AFTER_SECONDS
        workshop.step()
        self.assertEqual(started, [first["id"], second["id"], first["id"]])

    def test_a_discard_deletes_the_branch_and_the_bundle(self) -> None:
        entry = self.ask()
        report = self.build(entry)
        self.approve(report, install=False)
        self.assertEqual(len(nosa_upgrade.tidy(self.mirror, self.shared)), 1)
        self.assertEqual(git(self.mirror, "branch", "--list", report["branch"]).strip(), "")
        self.assertFalse(self_upgrade.file_for(self.shared, "ready", entry["id"], ".bundle").exists())
        self.assertTrue(self_upgrade.read(self_upgrade.file_for(self.shared, "ready", entry["id"]))["discarded"])
        self.assertEqual(nosa_upgrade.tidy(self.mirror, self.shared), [])
        self.assertIn("discard", self.install(entry["id"]))

    # ---------- install and rollback ----------

    def test_an_approved_upgrade_goes_in_is_recorded_and_rolls_back_in_one_command(self) -> None:
        entry = self.ask()
        report = self.build(entry)
        self.approve(report)
        line = self.install(entry["id"])
        self.assertIn("Installed", line)
        self.assertEqual(self.music(), "VOLUME = 5\nSTEP = 10\n")
        self.assertEqual(git(self.live, "rev-parse", "HEAD").strip(), report["commit"])
        self.assertEqual(self.restarts, [True])
        self.assertEqual(self_upgrade.state(self.shared, entry["id"]), "installed")
        ledger = nosa_auto.AutoLedger(self.vault).entries()
        self.assertEqual((ledger[-1].id, ledger[-1].state), (entry["id"], nosa_auto.WATCHING))
        self.assertIn("in already", self.install(entry["id"]))
        self.assertIn("Rolled back", nosa_upgrade.rollback(self.live, self.vault, "last", lambda: self.restarts.append(True)))
        self.assertEqual(self.music(), "VOLUME = 5\nSTEP = 1\n")
        self.assertEqual(len(self.restarts), 2)
        self.assertEqual(nosa_upgrade.rollback(self.live, self.vault, "last", lambda: None), "Nothing to roll back.")

    def test_nothing_goes_in_without_a_matching_yes(self) -> None:
        entry = self.ask()
        report = self.build(entry)
        self.assertIn("haven't answered", self.install(entry["id"]))
        self.approve({**report, "commit": "d" * 40})
        self.assertIn("doesn't match", self.install(entry["id"]))
        self.assertIn("isn't an upgrade's id", self.install("../../etc"))
        self.assertEqual(self.music(), "VOLUME = 5\nSTEP = 1\n")
        self.assertEqual(self.restarts, [])

    def test_moved_code_a_dirty_checkout_or_a_stopped_nosa_stop_it(self) -> None:
        entry = self.ask()
        self.approve(self.build(entry))
        nosa_auto.pause(self.vault, "stopped by you")
        self.assertIn("NOSA is stopped", self.install(entry["id"]))
        nosa_auto.resume(self.vault)
        (self.live / "notes.txt").write_text("mine", encoding="utf-8")
        self.assertIn("uncommitted changes", self.install(entry["id"]))
        git(self.live, "add", "-A")
        git(self.live, "commit", "-qm", "the owner's own change")
        self.assertIn("Nova's code moved", self.install(entry["id"]))
        self.assertEqual(self.restarts, [])

    def test_a_swapped_bundle_is_refused(self) -> None:
        entry = self.ask()
        report = self.build(entry)
        self.approve(report)
        other = self.build(self.ask("Make the volume step 20 instead of 1"), write=writer("VOLUME = 5\nSTEP = 20\n"))
        bundle = self_upgrade.file_for(self.shared, "ready", entry["id"], ".bundle")
        bundle.write_bytes(self_upgrade.file_for(self.shared, "ready", other["id"], ".bundle").read_bytes())
        self.assertIn("doesn't hold the commit you approved", self.install(entry["id"]))
        self.assertEqual(self.music(), "VOLUME = 5\nSTEP = 1\n")

    def test_the_list_says_where_each_one_is(self) -> None:
        entry = self.ask()
        self.assertIn("waiting for the workshop", nosa_upgrade.overview(self.shared)[0])
        self.approve(self.build(entry))
        self.assertIn("approved, not installed yet", nosa_upgrade.overview(self.shared)[0])
        self.assertEqual(nosa_upgrade.overview(Path(tempfile.mkdtemp())), ["No upgrade requests yet."])

    def test_answers_and_reports_are_plain_json_in_the_shared_folder(self) -> None:
        entry = self.ask()
        self.approve(self.build(entry))
        answer = json.loads(self_upgrade.file_for(self.shared, "answers", entry["id"]).read_text(encoding="utf-8"))
        self.assertEqual(set(answer), {"id", "install", "commit", "base", "by", "pc", "at"})


if __name__ == "__main__":
    unittest.main()

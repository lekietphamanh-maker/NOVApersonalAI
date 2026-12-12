import json
import os
import queue
import sqlite3
import sys
import types
import tempfile
import unittest
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest import mock

import nosa_vault


def make_data(folder: Path) -> None:
    (folder / "workplaces").mkdir(parents=True)
    (folder / "workplaces" / "board.json").write_text('{"notes": ["hi"]}', encoding="utf-8")
    (folder / "alfred_settings.json").write_text('{"voice": "kokoro"}', encoding="utf-8")
    (folder / "phone_token.txt").write_text("secret", encoding="utf-8")
    (folder / "whisper").mkdir()
    (folder / "whisper" / "model.bin").write_bytes(b"0" * 64)
    with closing(sqlite3.connect(folder / "memory.sqlite3")) as connection, connection:
        connection.execute("CREATE TABLE facts (fact TEXT)")
        connection.execute("INSERT INTO facts VALUES ('likes tea')")


class VaultTests(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.data, self.vault = self.root / "data", self.root / "vault"
        make_data(self.data)

    def test_a_backup_restores_whole_and_leaves_secrets_and_downloads_out(self) -> None:
        backup = nosa_vault.back_up(self.data, self.vault)
        manifest = nosa_vault.read_manifest(backup)
        self.assertEqual(set(manifest["files"]), {"alfred_settings.json", "memory.sqlite3", "workplaces/board.json"})
        self.assertEqual(manifest["skipped"]["phone_token.txt"], "secret")
        self.assertIn("whisper/model.bin", manifest["skipped"])

        restored = self.root / "restored"
        self.assertEqual(nosa_vault.restore(backup, restored), [])
        with closing(sqlite3.connect(restored / "memory.sqlite3")) as connection:
            self.assertEqual(connection.execute("SELECT fact FROM facts").fetchall(), [("likes tea",)])
        self.assertEqual((restored / "workplaces" / "board.json").read_text(encoding="utf-8"), '{"notes": ["hi"]}')

    def test_restore_refuses_a_folder_with_files_in_it(self) -> None:
        backup = nosa_vault.back_up(self.data, self.vault)
        with self.assertRaises(ValueError):
            nosa_vault.restore(backup, self.data)

    def test_a_tampered_backup_is_caught(self) -> None:
        backup = nosa_vault.back_up(self.data, self.vault)
        manifest = nosa_vault.read_manifest(backup)
        manifest["files"]["alfred_settings.json"] = "0" * 64
        manifest["files"]["../escape.txt"] = "0" * 64
        tampered = self.root / "tampered.zip"
        with zipfile.ZipFile(backup) as source, zipfile.ZipFile(tampered, "w") as target:
            for item in source.namelist():
                if item != nosa_vault.MANIFEST:
                    target.writestr(item, source.read(item))
            target.writestr(nosa_vault.MANIFEST, json.dumps(manifest))
        problems = nosa_vault.restore(tampered, self.root / "out")
        self.assertIn("alfred_settings.json: changed since it was backed up", problems)
        self.assertIn("../escape.txt: points outside the restore folder", problems)
        self.assertFalse((self.root / "escape.txt").exists())

    def test_only_the_newest_backups_are_kept(self) -> None:
        for day in range(1, 5):
            nosa_vault.back_up(self.data, self.vault, now=datetime(2026, 12, day, 3), keep=2)
        self.assertEqual([path.name for path in nosa_vault.backups(self.vault)],
                         ["nova-20261204-030000.zip", "nova-20261203-030000.zip"])

    def test_a_vault_inside_the_data_folder_is_never_backed_up_into_itself(self) -> None:
        inner = self.data / "vault"
        first = nosa_vault.back_up(self.data, inner, now=datetime(2026, 12, 1))
        second = nosa_vault.back_up(self.data, inner, now=datetime(2026, 12, 2))
        self.assertNotIn(f"vault/{first.name}", nosa_vault.read_manifest(second)["files"])

    def test_the_restore_drill_passes_on_good_data_and_fails_on_a_broken_database(self) -> None:
        result = nosa_vault.drill(self.data, self.vault)
        self.assertTrue(result.ok, result.problems)
        self.assertEqual(result.files, 3)
        self.assertIn("passed", result.line())

        (self.vault / "nova-19990101-000000.zip").write_bytes(b"not a zip")
        self.assertIn("restore failed", nosa_vault.check_backup(self.vault / "nova-19990101-000000.zip").line())
        (self.data / "notes_index.sqlite3").write_bytes(b"SQLite format 3\x00" + b"\xff" * 200)
        broken = nosa_vault.drill(self.data, self.vault)
        self.assertFalse(broken.ok)
        self.assertIn("failed", broken.line())


class DoctorVaultTests(unittest.TestCase):
    def test_doctor_warns_with_no_backup_or_one_older_than_two_days(self) -> None:
        import doctor
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            self.assertEqual(doctor.vault(folder).state, doctor.WARN)
            backup = folder / "nova-20261210-030000.zip"
            backup.write_bytes(b"")
            made = backup.stat().st_mtime
            self.assertEqual(doctor.vault(folder, now=made + 3600).state, doctor.OK)
            stale = doctor.vault(folder, now=made + 3 * 86400)
            self.assertEqual(stale.state, doctor.WARN)
            self.assertIn("3 days ago", stale.detail)


class TestLockTests(unittest.TestCase):
    def test_the_lock_names_every_changed_added_and_removed_test(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            repo, vault = Path(scratch) / "repo", Path(scratch) / "vault"
            (repo / "tests" / "golden").mkdir(parents=True)
            (repo / "tests" / "test_a.py").write_text("assert True\n", encoding="utf-8")
            (repo / "tests" / "test_b.py").write_text("assert True\n", encoding="utf-8")
            (repo / "tests" / "golden" / "hello.json").write_text("{}", encoding="utf-8")
            self.assertEqual(nosa_vault.lock_changes(repo, vault), ["no test lock yet"])
            self.assertEqual(nosa_vault.lock_tests(repo, vault), 3)
            self.assertEqual(nosa_vault.lock_changes(repo, vault), [])

            (repo / "tests" / "test_a.py").write_text("pass  # weakened\n", encoding="utf-8")
            (repo / "tests" / "test_b.py").unlink()
            (repo / "tests" / "test_c.py").write_text("\n", encoding="utf-8")
            self.assertEqual(nosa_vault.lock_changes(repo, vault),
                             ["changed: tests/test_a.py", "added: tests/test_c.py", "removed: tests/test_b.py"])
            self.assertEqual(nosa_vault.main(["check", str(repo), str(vault)]), 1)
            self.assertEqual(nosa_vault.main(["lock", str(repo), str(vault)]), 0)
            self.assertEqual(nosa_vault.main(["check", str(repo), str(vault)]), 0)

    def test_crlf_and_lf_copies_of_a_test_match_the_lock_but_a_changed_byte_does_not(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            repo, vault = Path(scratch) / "repo", Path(scratch) / "vault"
            (repo / "tests").mkdir(parents=True)
            (repo / "tests" / "test_a.py").write_bytes(b"x = 1\nassert x\n")
            nosa_vault.lock_tests(repo, vault)
            (repo / "tests" / "test_a.py").write_bytes(b"x = 1\r\nassert x\r\n")
            self.assertEqual(nosa_vault.lock_changes(repo, vault), [])
            (repo / "tests" / "test_a.py").write_bytes(b"x = 0\r\nassert x\r\n")
            self.assertEqual(nosa_vault.lock_changes(repo, vault), ["changed: tests/test_a.py"])

    def test_this_repo_has_a_fingerprint_for_its_own_tests(self) -> None:
        fingerprint = nosa_vault.locked_fingerprint(Path(__file__).resolve().parents[1])
        self.assertIn("tests/test_nosa_vault.py", fingerprint)
        self.assertFalse(any("__pycache__" in name for name in fingerprint))


def backups_app(data: Path):  # noqa: ANN201
    """Just enough of the dashboard to run its Vault jobs, with the data folder at `data`."""
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.modules["tkinter"] = types.SimpleNamespace(Tk=object, TclError=Exception)
    import dashboard

    app = types.SimpleNamespace(events=queue.Queue(), settings={}, state={"backups": {"running": False}}, updates=[])
    app._save_setting = app.settings.__setitem__
    app._update = lambda **changes: app.updates.append(changes)
    for name in ("_backup_folder", "_backups_state", "_act_backups", "_start_backup_job"):
        setattr(app, name, getattr(dashboard.AlfredApp, name).__get__(app))
    return app


class DashboardBackupTests(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.data = Path(scratch.name) / "data"
        make_data(self.data)
        patcher = mock.patch.dict(os.environ, {"ALFRED_DATA_DIR": str(self.data)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = backups_app(self.data)

    def test_back_up_now_and_the_drill_report_back_and_the_vault_defaults_inside_the_data_folder(self) -> None:
        self.assertEqual(self.app._backups_state()["folder"], str(self.data / "vault"))
        self.assertEqual(self.app._backups_state()["last"], "")
        self.assertIsNone(self.app._act_backups({"job": "backup"}))
        kind, line = self.app.events.get(timeout=30)
        self.assertEqual(kind, "backups_done")
        self.assertTrue(line.startswith("Backed up to nova-"), line)
        self.app._act_backups({"job": "drill"})
        self.assertIn("Restore drill passed", self.app.events.get(timeout=30)[1])
        self.assertEqual(self.app._backups_state()["count"], 2)

    def test_the_vault_folder_must_be_a_full_path(self) -> None:
        self.assertFalse(self.app._act_backups({"job": "folder", "folder": "relative/place"})["ok"])
        elsewhere = str(Path(self.data.parent, "ssd"))
        self.assertIsNone(self.app._act_backups({"job": "folder", "folder": elsewhere}))
        self.assertEqual(self.app._backups_state()["folder"], elsewhere)

    def test_a_job_while_one_runs_or_an_unknown_job_is_refused(self) -> None:
        self.app.state["backups"]["running"] = True
        self.assertFalse(self.app._act_backups({"job": "backup"})["ok"])
        self.assertFalse(self.app._act_backups({"job": "wipe"})["ok"])


if __name__ == "__main__":
    unittest.main()

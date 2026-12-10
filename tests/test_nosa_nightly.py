import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import nosa_nightly
import nosa_vault


class NightlyTests(unittest.TestCase):
    def test_every_check_runs_even_after_one_crashes_and_the_report_lands_in_the_vault(self) -> None:
        def crashes() -> tuple[bool, str]:
            raise RuntimeError("ollama went away")

        with tempfile.TemporaryDirectory() as scratch:
            vault = Path(scratch)
            ok, report = nosa_nightly.run([("first", lambda: (True, "fine")), ("second", crashes),
                                           ("third", lambda: (True, "also fine"))], vault, datetime(2026, 12, 10, 2, 30))
            self.assertFalse(ok)
            self.assertEqual(report, vault / "nightly" / "20261210.md")
            text = report.read_text(encoding="utf-8")
            self.assertIn("- ok   first: fine", text)
            self.assertIn("- FAIL second: crashed: RuntimeError: ollama went away", text)
            self.assertIn("- ok   third: also fine", text)

    def test_the_drill_and_lock_checks_on_a_real_backup_and_lock(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            data, vault, repo = root / "data", root / "vault", root / "repo"
            data.mkdir()
            (data / "alfred_settings.json").write_text("{}", encoding="utf-8")
            (repo / "tests").mkdir(parents=True)
            (repo / "tests" / "test_a.py").write_text("\n", encoding="utf-8")

            self.assertEqual(nosa_nightly.drill_check(vault), (False, "no backup in the Vault yet"))
            nosa_vault.back_up(data, vault)
            ok, detail = nosa_nightly.drill_check(vault)
            self.assertTrue(ok, detail)

            self.assertFalse(nosa_nightly.lock_check(repo, vault)[0])
            nosa_vault.lock_tests(repo, vault)
            self.assertEqual(nosa_nightly.lock_check(repo, vault), (True, "the tests match the lock"))

    def test_the_standard_run_has_all_six_checks_in_order(self) -> None:
        names = [name for name, _check in nosa_nightly.standard_checks(Path("."), Path("."))]
        self.assertEqual(names, ["restore drill", "test lock", "fake desktop", "golden conversations", "drift", "reviewer"])


if __name__ == "__main__":
    unittest.main()

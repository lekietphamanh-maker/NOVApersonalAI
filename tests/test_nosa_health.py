"""NOSA's health watch: a change is worse when problems more than double, when a new failure names a changed file,
when Nova keeps restarting, or when it reached for a host off the allow list; then auto mode rolls it back by itself
(and pauses for a refused host). A quiet day keeps it."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import nosa_auto
import nosa_health
from tests.test_nosa_auto import make_branch, make_data, make_live

APPLIED = datetime(2026, 12, 14, 3, 30)


def line(when: datetime, level: str, message: str) -> str:
    return f"{when:%Y-%m-%d %H:%M:%S},000 {level} {message}"


def traceback_in(file: str, error: str = "KeyError: 'temp'") -> str:
    return f'Traceback (most recent call last):\n  File "C:\\\\Nova\\\\{file}", line 40, in fetch\n{error}'


class JudgeTests(unittest.TestCase):
    def judge(self, text: str, files: list[str] | None = None, hours: int = 6, refused: list[str] | None = None):
        return nosa_health.judge(nosa_health.records(text), refused or [], APPLIED, APPLIED + timedelta(hours=hours),
                                 files or ["music.py"])

    def test_the_same_rate_of_problems_as_the_day_before_is_not_worse(self) -> None:
        before = [line(APPLIED - timedelta(hours=h), "ERROR", "weather timed out") for h in range(1, 25)]
        after = [line(APPLIED + timedelta(hours=h), "ERROR", "weather timed out") for h in range(1, 6)]
        self.assertFalse(self.judge("\n".join(before + after)).worse)

    def test_problems_more_than_doubling_is_worse_and_handled_tracebacks_count(self) -> None:
        before = [line(APPLIED - timedelta(hours=12), "ERROR", "weather timed out")]
        after = [f"{line(APPLIED + timedelta(minutes=m), 'INFO', 'route failed')}\n{traceback_in('maps.py')}"
                 for m in range(0, 40, 10)]
        verdict = self.judge("\n".join(before + after))
        self.assertTrue(verdict.worse)
        self.assertIn("4 problems", verdict.reason)

    def test_one_new_failure_naming_a_changed_file_is_enough(self) -> None:
        text = f"{line(APPLIED + timedelta(hours=1), 'ERROR', 'music watcher died')}\n{traceback_in('music.py')}"
        self.assertTrue(self.judge(text).worse)
        self.assertFalse(self.judge(text, files=["notes.py"]).worse)

    def test_a_crash_loop_is_worse(self) -> None:
        starts = [line(APPLIED + timedelta(minutes=m), "INFO", "doctor\nall fine") for m in range(0, 50, 10)]
        self.assertIn("started 5 times", self.judge("\n".join(starts)).reason)

    def test_a_refused_host_is_worse_at_once(self) -> None:
        verdict = self.judge("", refused=["evil.example"])
        self.assertTrue(verdict.worse and verdict.refused_host)

    def test_refusals_and_rotated_logs_are_read_from_the_data_folder(self) -> None:
        data = Path(tempfile.mkdtemp())
        (data / "nova.log.1").write_text(line(APPLIED - timedelta(hours=1), "ERROR", "old") + "\n", encoding="utf-8")
        (data / "nova.log").write_text(line(APPLIED + timedelta(hours=1), "ERROR", "new") + "\n", encoding="utf-8")
        (data / "egress.log").write_text(f"{(APPLIED - timedelta(hours=1)).isoformat()} refused before.example\n"
                                         f"{(APPLIED + timedelta(hours=1)).isoformat()} refused after.example\n",
                                         encoding="utf-8")
        self.assertEqual(["old", "new"], [r.message for r in nosa_health.read_log(data)])
        self.assertEqual(["after.example"], nosa_health.refused_hosts(data, APPLIED))


class WatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.live, self.vault, self.data = make_live(), Path(tempfile.mkdtemp()), make_data()
        make_branch(self.live, "nova-fix/a", "music.py", "VOLUME = 10\nSTEP = 1\n")
        self.entry = nosa_auto.apply_change(self.live, "nova-fix/a", "louder", "a1", self.vault, self.data, APPLIED)
        self.alerts: list[str] = []
        self.restarts: list[bool] = []

    def watch(self, hours: int) -> list[str]:
        return nosa_auto.watch(self.live, self.vault, self.data, APPLIED + timedelta(hours=hours),
                               alert=self.alerts.append, restart=lambda: self.restarts.append(True))

    def test_a_worse_change_is_rolled_back_alerted_and_nova_restarted(self) -> None:
        (self.data / "nova.log").write_text(
            f"{line(APPLIED + timedelta(hours=1), 'ERROR', 'music watcher died')}\n{traceback_in('music.py')}\n",
            encoding="utf-8")
        self.watch(2)
        self.assertEqual("VOLUME = 5\nSTEP = 1\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertEqual(nosa_auto.ROLLED_BACK, nosa_auto.AutoLedger(self.vault).entries()[0].state)
        self.assertIn("Rolled back louder", self.alerts[0])
        self.assertIn("Rolled back louder", (self.vault / "auto" / "alerts.md").read_text(encoding="utf-8"))
        self.assertEqual([True], self.restarts)

    def test_a_refused_host_also_pauses_auto_mode(self) -> None:
        (self.data / "egress.log").write_text(f"{(APPLIED + timedelta(hours=1)).isoformat()} refused evil.example\n",
                                              encoding="utf-8")
        self.watch(2)
        self.assertIn("evil.example", nosa_auto.paused(self.vault))

    def test_a_quiet_day_keeps_the_change(self) -> None:
        self.assertEqual([], self.watch(5))
        self.assertEqual(nosa_auto.WATCHING, nosa_auto.AutoLedger(self.vault).entries()[0].state)
        self.watch(24)
        self.assertEqual(nosa_auto.KEPT, nosa_auto.AutoLedger(self.vault).entries()[0].state)
        self.assertEqual("VOLUME = 10\nSTEP = 1\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertEqual([], self.restarts)


if __name__ == "__main__":
    unittest.main()

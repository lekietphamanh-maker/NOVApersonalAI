"""The one scheduler (S11): cron lines, catch-up after the PC was off, no missed or double runs across a reboot."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from scheduler import Job, Scheduler, daily_cron, next_time, parse_cron


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class CronTests(unittest.TestCase):
    def test_next_time(self) -> None:
        friday = datetime(2026, 12, 11, 7, 45)
        self.assertEqual(next_time("30 7 * * *", friday), datetime(2026, 12, 12, 7, 30))
        self.assertEqual(next_time("30 7 * * 1-5", friday), datetime(2026, 12, 14, 7, 30))  # past the weekend
        self.assertEqual(next_time("0 18 * * 0", friday), datetime(2026, 12, 13, 18, 0))  # Sunday
        self.assertEqual(next_time("0 18 * * 7", friday), datetime(2026, 12, 13, 18, 0))  # 7 is Sunday too
        self.assertEqual(next_time("0 9 1 * *", friday), datetime(2027, 1, 1, 9, 0))
        self.assertEqual(next_time("*/15 * * * *", friday), datetime(2026, 12, 11, 8, 0))
        self.assertEqual(next_time("* * * * *", friday.replace(second=30)), datetime(2026, 12, 11, 7, 46))
        self.assertEqual(next_time("0 0 29 2 *", friday), datetime(2028, 2, 29, 0, 0))
        # Day and weekday both given: either one will do.
        self.assertEqual(next_time("0 9 13 * 1", friday), datetime(2026, 12, 13, 9, 0))

    def test_a_time_of_day(self) -> None:
        self.assertEqual(daily_cron("06:00", "06:00"), "0 6 * * *")
        self.assertEqual(daily_cron("7:05", "06:00"), "5 7 * * *")
        for bad in ("nonsense", "25:00", None, "6"):
            self.assertEqual(daily_cron(bad, "05:30"), "30 5 * * *", bad)

    def test_bad_lines_say_how_to_write_one(self) -> None:
        for line in ("", "30 7 * *", "61 7 * * *", "30 24 * * *", "* * 0 * *", "* * * 13 *", "* * * * 8", "a * * * *",
                     "*/0 * * * *", "5-1 * * * *"):
            with self.assertRaisesRegex(ValueError, "cron line", msg=line):
                parse_cron(line)
        with self.assertRaisesRegex(ValueError, "never"):
            next_time("0 0 31 2 *", datetime(2026, 1, 1))


class SchedulerTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "scheduler.json"
        self.clock = Clock(datetime(2026, 12, 11, 5, 59))

    def scheduler(self, *jobs: Job, last_runs: dict | None = None) -> Scheduler:
        scheduler = Scheduler(self.path, self.clock)
        scheduler.sync(jobs, (last_runs or {}).get)
        return scheduler

    def test_runs_at_its_time_once(self) -> None:
        news = Job("news", "0 6 * * *", same_day=True)
        scheduler = self.scheduler(news, last_runs={"news": datetime(2026, 12, 10, 6, 0)})
        self.assertEqual(scheduler.claim(), [])
        self.clock.now = datetime(2026, 12, 11, 6, 0, 20)
        self.assertEqual(scheduler.claim(), ["news"])
        self.assertEqual(scheduler.claim(), [])  # running
        scheduler.finished("news", note="12 stories", cost_usd=0.0)
        self.assertEqual(scheduler.claim(), [])  # done for today
        run = scheduler.runs()[0]
        self.assertEqual((run["job"], run["due"], run["outcome"], run["note"]), ("news", "2026-12-11T06:00", "done", "12 stories"))
        self.assertEqual(scheduler.upcoming()[0]["next"], "2026-12-12T06:00")

    def test_no_missed_or_double_runs_across_a_reboot(self) -> None:
        jobs = (Job("brief", "0 5 * * *"), Job("news", "0 6 * * *", same_day=True))
        first = self.scheduler(*jobs, last_runs={"brief": datetime(2026, 12, 11, 5, 0), "news": datetime(2026, 12, 10, 6)})
        self.clock.now = datetime(2026, 12, 11, 6, 1)
        self.assertEqual(first.claim(), ["news"])
        first.finished("news")
        # Nova restarts: the news already ran today, so it doesn't run again.
        second = self.scheduler(*jobs)
        self.assertEqual(second.claim(), [])
        # Off all night and back after 05:00 and 06:00: each catches up once, not once per missed time.
        self.clock.now = datetime(2026, 12, 12, 7, 30)
        third = self.scheduler(*jobs)
        self.assertEqual(sorted(third.claim()), ["brief", "news"])
        third.finished("brief")
        third.finished("news")
        self.assertEqual(self.scheduler(*jobs).claim(), [])

    def test_a_run_cut_off_by_a_restart_runs_once_more(self) -> None:
        job = Job("brief", "0 5 * * *")
        self.clock.now = datetime(2026, 12, 11, 5, 0)
        first = self.scheduler(job, last_runs={"brief": datetime(2026, 12, 10, 5)})
        self.assertEqual(first.claim(), ["brief"])  # Nova stops before it finishes
        self.clock.now = datetime(2026, 12, 11, 5, 3)
        second = self.scheduler(job)
        self.assertEqual(second.runs()[0]["outcome"], "interrupted")
        self.assertEqual(second.claim(), ["brief"])
        second.finished("brief")
        self.assertEqual(self.scheduler(job).claim(), [])

    def test_a_same_day_job_never_runs_days_late(self) -> None:
        skill = Job("skill:plan-today", "30 7 * * *", same_day=True)
        self.scheduler(skill, last_runs={"skill:plan-today": datetime(2026, 12, 8, 7, 30)})
        self.clock.now = datetime(2026, 12, 11, 6, 0)  # back on Friday before 07:30
        scheduler = self.scheduler(skill)
        self.assertEqual(scheduler.claim(), [])
        self.assertEqual(scheduler.runs()[0]["outcome"], "missed")
        self.clock.now = datetime(2026, 12, 11, 7, 30)
        self.assertEqual(scheduler.claim(), ["skill:plan-today"])

    def test_a_same_day_job_back_later_that_day_still_runs(self) -> None:
        skill = Job("skill:plan-today", "30 7 * * *", same_day=True)
        self.scheduler(skill, last_runs={"skill:plan-today": datetime(2026, 12, 9, 7, 30)})
        self.clock.now = datetime(2026, 12, 11, 9, 0)
        self.assertEqual(self.scheduler(skill).claim(), ["skill:plan-today"])

    def test_a_new_job_whose_time_passed_today_runs_today(self) -> None:
        self.clock.now = datetime(2026, 12, 11, 9, 0)
        self.assertEqual(self.scheduler(Job("news", "0 6 * * *", same_day=True)).claim(), ["news"])

    def test_waits_until_ready(self) -> None:
        self.clock.now = datetime(2026, 12, 11, 9, 0)
        scheduler = self.scheduler(Job("skill:a", "0 8 * * *"), Job("skill:b", "0 8 * * *"))
        started: list[str] = []

        def one_at_a_time(name: str) -> bool:
            started.append(name)
            return len(started) == 1
        self.assertEqual(scheduler.claim(one_at_a_time), ["skill:a"])
        scheduler.finished("skill:a")
        self.assertEqual(scheduler.claim(), ["skill:b"])

    def test_a_changed_time_waits_for_its_next_time_and_a_dropped_job_goes(self) -> None:
        self.clock.now = datetime(2026, 12, 11, 9, 0)
        scheduler = self.scheduler(Job("news", "0 6 * * *"), Job("brief", "0 5 * * *"),
                                   last_runs={"news": datetime(2026, 12, 11, 6), "brief": datetime(2026, 12, 11, 5)})
        scheduler.sync([Job("news", "0 8 * * *")])
        self.assertEqual(scheduler.claim(), [])
        self.assertEqual([entry["job"] for entry in scheduler.upcoming()], ["news"])
        self.assertEqual(scheduler.upcoming()[0]["next"], "2026-12-12T08:00")

    def test_quiet_jobs_log_only_what_they_did(self) -> None:
        self.clock.now = datetime(2026, 12, 11, 9, 0)
        scheduler = self.scheduler(Job("reminders", "* * * * *", quiet=True))
        for said in ("", "", "Reminder: call mom."):
            self.assertEqual(scheduler.claim(), ["reminders"])
            scheduler.finished("reminders", note=said)
            self.clock.now += timedelta(minutes=1)
        self.assertEqual([run["note"] for run in scheduler.runs()], ["Reminder: call mom."])
        self.assertEqual(scheduler.upcoming(), [])  # every minute: not worth listing

    def test_finishing_a_job_that_isnt_running_changes_nothing(self) -> None:
        scheduler = self.scheduler(Job("news", "0 6 * * *"))
        scheduler.finished("news", note="a run started by hand")
        scheduler.finished("gone")
        self.assertEqual(scheduler.runs(), [])

    def test_a_damaged_file_starts_fresh(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        self.clock.now = datetime(2026, 12, 11, 9, 0)
        self.assertEqual(self.scheduler(Job("news", "0 6 * * *")).claim(), ["news"])


if __name__ == "__main__":
    unittest.main()

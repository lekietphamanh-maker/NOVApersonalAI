"""The dashboard's side of the one scheduler (S11): which jobs exist, what each run does, and that a restart neither
repeats nor drops a run."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
import unittest.mock
from datetime import datetime
from pathlib import Path

try:
    import tkinter  # noqa: F401
except ImportError:
    sys.modules["tkinter"] = types.SimpleNamespace(Tk=object, TclError=Exception)

import dashboard  # noqa: E402
from reminders import Reminders
from scheduler import Scheduler
from skills import Skills


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class ScheduleWiringTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.folder, self.clock = folder, Clock(datetime(2026, 12, 11, 5, 50))
        self.reminders = Reminders(folder / "reminders.json", self.clock)
        self.reminders.add("call mom", "2026-12-11 06:05")
        self.skills = Skills(folder / "vault")
        self.said: list[str] = []
        self.started: list[str] = []
        self.app = self.make_app()

    def make_app(self) -> types.SimpleNamespace:
        app = types.SimpleNamespace(
            closing=False, news_running=False, running_skill=None, relay_delivered=set(), skills=self.skills,
            settings={"news_on": True, "news_run_at": "06:00"}, reminders=self.reminders,
            state={"switches": {"brief": True}, "brief_loading": False, "busy": False, "reminders": []},
            schedule=Scheduler(self.folder / "scheduler.json", self.clock),
            voice=types.SimpleNamespace(say=self.said.append), _append_chat=lambda *_args: None,
            _toast=lambda *_args: None, _update=lambda **_changes: None,
            root=types.SimpleNamespace(after=lambda _ms, _callback: None),
            _news=lambda: types.SimpleNamespace(runs=lambda _limit: [{"started_at": "2026-12-10T11:00:00Z"}]),
            _start_news_run=lambda: self.started.append("news"),
            _load_brief=lambda force: self.started.append("brief") or True,
            _start_skill=lambda skill, said=None: self.started.append(skill.name), _skills_state=lambda: {})
        for method in ("_schedule_tick", "_scheduled_jobs", "_last_known_run", "_run_job", "_say_due_reminders",
                       "_reminders_state"):
            setattr(app, method, types.MethodType(getattr(dashboard.AlfredApp, method), app))
        return app

    def test_each_job_runs_once_at_its_time(self) -> None:
        self.app._schedule_tick()  # 05:50: the brief (05:00) catches up; the news waits for 06:00
        self.assertEqual(self.started, ["brief"])
        self.clock.now = datetime(2026, 12, 11, 6, 5, 10)
        self.app._schedule_tick()
        self.app._schedule_tick()  # the same minute again: nothing twice
        self.assertEqual(self.started, ["brief", "news"])
        self.assertEqual(self.said, ["Reminder: call mom."])

    def test_a_restart_neither_repeats_nor_drops_a_run(self) -> None:
        self.clock.now = datetime(2026, 12, 11, 6, 1)
        self.app._schedule_tick()
        self.assertEqual(sorted(self.started), ["brief", "news"])
        self.app.schedule.finished("news", note="Done: 12 stories.")
        # The brief was still loading when Nova closed: it runs again after the restart, the news doesn't.
        self.started.clear()
        self.clock.now = datetime(2026, 12, 11, 6, 3)
        restarted = self.make_app()
        restarted._schedule_tick()
        self.assertEqual(self.started, ["brief"])
        outcomes = {run["job"]: run["outcome"] for run in restarted.schedule.runs()}
        self.assertEqual(outcomes, {"news": "done", "brief": "interrupted"})

    def test_turning_the_news_off_drops_its_job(self) -> None:
        self.app.settings["news_on"] = False
        self.app.state["switches"]["brief"] = False
        self.clock.now = datetime(2026, 12, 11, 9, 0)
        self.app._schedule_tick()
        self.assertEqual(self.started, [])
        self.assertEqual(self.app.schedule.upcoming(), [])

    def test_a_skill_on_a_schedule_waits_while_nova_is_busy(self) -> None:
        self.skills.ensure_defaults()  # "plan-today" runs daily 07:30
        self.app.settings["news_on"] = False
        self.app.state["switches"]["brief"] = False
        self.clock.now = datetime(2026, 12, 11, 7, 31)
        self.app.state["busy"] = True
        self.app._schedule_tick()
        self.assertEqual(self.started, [])
        self.app.state["busy"] = False
        self.app._schedule_tick()
        self.assertEqual(self.started, ["plan-today"])


class BriefFailureTests(unittest.TestCase):
    def test_a_brief_that_blows_up_still_answers_so_it_never_stays_loading(self) -> None:
        events: list[tuple] = []
        app = types.SimpleNamespace(
            state={"settings": {"interests": ["games"], "brief_region": "US", "news_outlets": []}, "brief_loading": False},
            agent=types.SimpleNamespace(brief=None), events=types.SimpleNamespace(put=events.append),
            _update=lambda **changes: app.state.update(changes))
        app._load_brief = types.MethodType(dashboard.AlfredApp._load_brief, app)
        with unittest.mock.patch.object(dashboard.daily_brief, "load_today", return_value=None), \
                unittest.mock.patch.object(dashboard.daily_brief, "refresh", side_effect=RuntimeError("bad page")), \
                unittest.mock.patch.object(dashboard.threading, "Thread",
                                           lambda target, **_kw: types.SimpleNamespace(start=target)):
            self.assertTrue(app._load_brief(force=True))
        (kind, brief), = events
        self.assertEqual(kind, "brief")
        self.assertEqual(brief["errors"], ["the brief: bad page"])
        self.assertEqual(brief["interests"], ["games"])


if __name__ == "__main__":
    unittest.main()

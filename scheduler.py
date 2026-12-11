"""One scheduler for Nova's timed jobs (S11): the brief with its daily watch, reminders, the news desk and scheduled
skills. Shaped like OpenJarvis's TaskScheduler (Apache-2.0, https://github.com/open-jarvis/OpenJarvis): a cron line per
job, the next run saved to disk, a log of every run. This is our own implementation.

- A job is claimed before it starts: its next time moves on and the file is saved first, so a restart can't run it
  twice. A job a restart cut off is run once more when Nova is back ("interrupted").
- Times missed while the PC was off or asleep are caught up once, not once per missed time. A same-day job (the news,
  skills) catches up only on the day it was due; an older miss is logged as missed and waits for its next time.
- Each run is logged with when it was due, how long it took, how it ended and what it cost (US dollars, when known).
  Quiet jobs (reminders, every minute) are logged only when they did something.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable, NamedTuple

from atomic_file import atomic_write

MINUTE = timedelta(minutes=1)
SEARCH_DAYS = 4 * 366  # far enough for a 29 February
LOG_SIZE = 200
TIME_FORMAT = "%Y-%m-%dT%H:%M"


@dataclass(frozen=True)
class Job:
    name: str
    cron: str
    same_day: bool = False  # caught up only on the day it was due
    quiet: bool = False  # logged only when its run says what it did


def _field(text: str, low: int, high: int) -> frozenset[int]:
    values: set[int] = set()
    for part in text.split(","):
        span, _, step_text = part.partition("/")
        step = int(step_text) if step_text else 1
        if span == "*":
            start, end = low, high
        elif "-" in span:
            start, end = (int(value) for value in span.split("-", 1))
        else:
            start = end = int(span)
            end = high if step_text else end
        if step < 1 or not low <= start <= end <= high:
            raise ValueError
        values.update(range(start, end + 1, step))
    return frozenset(values)


def daily_cron(at: object, default: str) -> str:
    """A cron line for every day at "HH:MM" (the default time when it isn't one)."""
    try:
        hours, minutes = (int(part) for part in str(at).split(":"))
        if not (0 <= hours <= 23 and 0 <= minutes <= 59):
            raise ValueError
    except ValueError:
        return daily_cron(default, "06:00")
    return f"{minutes} {hours} * * *"


class Cron(NamedTuple):
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]  # 0 = Sunday
    day_given: bool
    weekday_given: bool

    def day_matches(self, moment: datetime) -> bool:
        if moment.month not in self.months:
            return False
        by_date, by_weekday = moment.day in self.days, (moment.weekday() + 1) % 7 in self.weekdays
        # Cron's rule: when both the day of the month and the weekday are given, either one is enough.
        return (by_date or by_weekday) if self.day_given and self.weekday_given else (by_date and by_weekday)


def parse_cron(text: str) -> Cron:
    """A cron line (minute hour day month weekday), or ValueError saying how to write one."""
    parts = str(text).split()
    try:
        if len(parts) != 5:
            raise ValueError
        return Cron(_field(parts[0], 0, 59), _field(parts[1], 0, 23), _field(parts[2], 1, 31), _field(parts[3], 1, 12),
                    frozenset(day % 7 for day in _field(parts[4], 0, 7)), parts[2] != "*", parts[4] != "*")
    except ValueError:
        raise ValueError(f'"{text}" isn\'t a cron line: five fields, minute hour day month weekday, '
                         'e.g. "30 7 * * 1-5" for 07:30 on weekdays') from None


def next_time(cron: str, after: datetime) -> datetime:
    """The first minute after `after` that the cron line names."""
    rule = parse_cron(cron)
    moment = after.replace(second=0, microsecond=0) + MINUTE
    end = moment + timedelta(days=SEARCH_DAYS)
    while moment < end:
        if not rule.day_matches(moment):
            moment = (moment + timedelta(days=1)).replace(hour=0, minute=0)
        elif moment.hour not in rule.hours:
            moment = (moment + timedelta(hours=1)).replace(minute=0)
        elif moment.minute not in rule.minutes:
            moment += MINUTE
        else:
            return moment
    raise ValueError(f'"{cron}" never comes round')


class Scheduler:
    def __init__(self, path: Path, clock: Callable[[], datetime] = datetime.now) -> None:
        self.path, self.clock = Path(path), clock
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        saved = self._load()
        self._state: dict[str, dict] = saved.get("jobs", {})
        self._runs: list[dict] = saved.get("runs", [])[-LOG_SIZE:]
        now = self.clock()
        for name, state in self._state.items():
            if state.get("running"):  # Nova stopped while it ran: due again at the time it was running for
                self._log(name, state.get("slot") or state["running"], "interrupted", note="Nova stopped while it ran")
                state.update(next=state.get("slot") or now.strftime(TIME_FORMAT), running=None)

    def _load(self) -> dict:
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            return saved if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        atomic_write(self.path, json.dumps({"jobs": self._state, "runs": self._runs}, ensure_ascii=False, indent=1))

    def _log(self, name: str, slot: str, outcome: str, seconds: float = 0.0, note: str = "",
             cost_usd: float | None = None) -> None:
        self._runs = [*self._runs, {"job": name, "due": slot, "outcome": outcome, "seconds": round(seconds, 1),
                                    "note": note[:200], "cost_usd": cost_usd}][-LOG_SIZE:]

    def sync(self, jobs: Iterable[Job], last_run: Callable[[str], datetime | None] = lambda name: None) -> None:
        """Sets the jobs. A new job starts from its last known run (from before the scheduler, e.g. the news desk's
        own records), else as if it last ran a day ago, so a daily time already passed today still runs today. A job
        whose cron line changed waits for its next time; a job no longer listed is dropped."""
        wanted = {job.name: job for job in jobs}
        for job in wanted.values():
            parse_cron(job.cron)
        now = self.clock()
        with self._lock:
            changed = set(self._state) - set(wanted)
            for name in changed:
                del self._state[name]
            for name, job in wanted.items():
                state = self._state.get(name)
                if state is not None and state.get("cron") == job.cron:
                    continue
                since = last_run(name) if state is None else now
                start = since or now - timedelta(days=1)
                self._state[name] = {"cron": job.cron, "next": next_time(job.cron, start).strftime(TIME_FORMAT),
                                     "last": state.get("last") if state else None, "running": None, "slot": None}
                changed.add(name)
            self._jobs = wanted
            if changed:
                self._save()

    def claim(self, ready: Callable[[str], bool] = lambda name: True) -> list[str]:
        """The jobs due now that `ready` lets start, each marked running and moved on to its next time, saved before
        they start."""
        now = self.clock()
        claimed: list[str] = []
        changed = False
        with self._lock:
            for name, job in self._jobs.items():
                state = self._state[name]
                due = datetime.strptime(state["next"], TIME_FORMAT)
                if job.same_day and due.date() < now.date() and not state["running"]:
                    self._log(name, state["next"], "missed", note="the PC was off or asleep that day")
                    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
                    due = next_time(job.cron, midnight - MINUTE)  # today's time, which may still be due
                    state["next"], changed = due.strftime(TIME_FORMAT), True
                if state["running"] or due > now or not ready(name):
                    continue
                state.update(running=now.isoformat(timespec="seconds"), slot=state["next"],
                             next=next_time(job.cron, now).strftime(TIME_FORMAT))
                claimed.append(name)
            if claimed or changed:
                self._save()
        return claimed

    def finished(self, name: str, ok: bool = True, note: str = "", cost_usd: float | None = None) -> None:
        """Ends a claimed run and logs it. A job that isn't running (a manual run, for example) is left alone."""
        with self._lock:
            state = self._state.get(name)
            if not state or not state.get("running"):
                return
            seconds = (self.clock() - datetime.fromisoformat(state["running"])).total_seconds()
            if note or not (job := self._jobs.get(name)) or not job.quiet:
                self._log(name, state["slot"], "done" if ok else "failed", seconds, note, cost_usd)
            state.update(running=None, slot=None, last=state["running"])
            self._save()

    def running(self, name: str) -> bool:
        with self._lock:
            return bool(self._state.get(name, {}).get("running"))

    def runs(self, limit: int = 20) -> list[dict]:
        with self._lock:
            return list(reversed(self._runs[-limit:]))

    def upcoming(self) -> list[dict]:
        with self._lock:
            return sorted(({"job": name, "next": state["next"], "last": state.get("last")}
                           for name, state in self._state.items() if not self._jobs.get(name, Job("", "")).quiet),
                          key=lambda entry: entry["next"])

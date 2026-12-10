"""Run budgets for NOSA's own jobs (the Reviewer, self-coding): runs, minutes and money per day, with a warning at
80% and a hard stop at the limit. A run must fit its reserve under the limit before it starts.

Shaped like paperclip's budget policies (MIT, paperclipai/paperclip): a warning percent, a hard stop and a reserve
per run. Paperclip counts only dollars, so subscription runs (Claude Code on the owner's plan) cost $0 and never
stop; Nova also counts runs and minutes, which is what a subscription run actually spends. The code is Nova's own."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

WARN_SHARE = 0.8


@dataclass(frozen=True)
class Budget:
    runs: int  # per local calendar day
    minutes: float
    cents: int  # 0: no paid usage at all (subscription runs record 0 cents)
    reserve_minutes: float  # what one run is assumed to take until it reports


BUDGETS = {
    "reviewer": Budget(runs=2, minutes=60, cents=0, reserve_minutes=20),
    "self_coding": Budget(runs=6, minutes=180, cents=0, reserve_minutes=30),
}


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: str = ""
    warning: str = ""


class RunLedger:
    """One JSON line per finished run: {"job", "started", "minutes", "cents"}. Append-only."""

    def __init__(self, path: Path, budgets: dict[str, Budget] | None = None) -> None:
        self.path = path
        self.budgets = budgets or BUDGETS

    def _today(self, job: str, now: datetime) -> list[dict]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        runs = []
        for line in lines:
            try:
                run = json.loads(line)
                if run["job"] == job and datetime.fromisoformat(run["started"]).date() == now.date():
                    runs.append(run)
            except (ValueError, KeyError, TypeError):
                continue  # a torn last line after a crash costs nothing
        return runs

    def spent(self, job: str, now: datetime | None = None) -> tuple[int, float, int]:
        runs = self._today(job, now or datetime.now())
        return len(runs), sum(float(run["minutes"]) for run in runs), sum(int(run["cents"]) for run in runs)

    def may_start(self, job: str, now: datetime | None = None) -> Verdict:
        budget = self.budgets.get(job)
        if budget is None:
            return Verdict(False, f"{job} has no budget, so it never runs")
        runs, minutes, cents = self.spent(job, now)
        if runs >= budget.runs:
            return Verdict(False, f"{job} already ran {runs} times today (limit {budget.runs})")
        if minutes + budget.reserve_minutes > budget.minutes:
            return Verdict(False, f"{job} has {budget.minutes - minutes:.0f} of {budget.minutes:.0f} minutes left today, "
                                  f"less than one run needs ({budget.reserve_minutes:.0f})")
        if cents > budget.cents:
            return Verdict(False, f"{job} spent ${cents / 100:.2f} today (limit ${budget.cents / 100:.2f})")
        near = [name for used, limit, name in ((runs + 1, budget.runs, "runs"),
                                               (minutes + budget.reserve_minutes, budget.minutes, "minutes"))
                if used >= limit * WARN_SHARE]
        return Verdict(True, warning=f"{job} is near today's limit for {' and '.join(near)}" if near else "")

    def record(self, job: str, started: datetime, minutes: float, cents: int = 0) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps({"job": job, "started": started.isoformat(timespec="seconds"),
                                     "minutes": round(minutes, 2), "cents": int(cents)}) + "\n")

    def over_budget(self, job: str, now: datetime | None = None) -> bool:
        """A paid run that already overspent stops its job for the day, whatever else is left."""
        budget = self.budgets.get(job)
        return budget is None or self.spent(job, now)[2] > budget.cents

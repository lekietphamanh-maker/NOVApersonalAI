import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from nosa_budget import Budget, RunLedger

MORNING = datetime(2026, 12, 10, 9, 0)


class RunBudgetTests(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.ledger = RunLedger(Path(scratch.name) / "runs.jsonl",
                                {"reviewer": Budget(runs=3, minutes=60, cents=0, reserve_minutes=15)})

    def test_runs_until_the_daily_run_limit_then_stops_and_a_new_day_starts_fresh(self) -> None:
        self.assertEqual(self.ledger.may_start("reviewer", MORNING).warning, "")
        for _ in range(3):
            self.assertTrue(self.ledger.may_start("reviewer", MORNING).ok)
            self.ledger.record("reviewer", MORNING, 5)
        refused = self.ledger.may_start("reviewer", MORNING)
        self.assertFalse(refused.ok)
        self.assertIn("ran 3 times today", refused.reason)
        self.assertTrue(self.ledger.may_start("reviewer", datetime(2026, 12, 11, 9, 0)).ok)

    def test_a_run_whose_reserve_doesnt_fit_the_minutes_left_is_refused_and_near_the_limit_warns(self) -> None:
        self.ledger.record("reviewer", MORNING, 35)  # 35 used + 15 reserved passes 80% of 60
        near = self.ledger.may_start("reviewer", MORNING)
        self.assertTrue(near.ok)
        self.assertIn("minutes", near.warning)
        self.ledger.record("reviewer", MORNING, 15)
        refused = self.ledger.may_start("reviewer", MORNING)
        self.assertFalse(refused.ok)
        self.assertIn("10 of 60 minutes left", refused.reason)

    def test_subscription_runs_cost_nothing_but_any_paid_spend_stops_a_zero_dollar_job(self) -> None:
        self.ledger.record("reviewer", MORNING, 1, cents=0)
        self.assertFalse(self.ledger.over_budget("reviewer", MORNING))
        self.ledger.record("reviewer", MORNING, 1, cents=12)
        self.assertTrue(self.ledger.over_budget("reviewer", MORNING))
        self.assertIn("spent $0.12", self.ledger.may_start("reviewer", MORNING).reason)

    def test_an_unknown_job_never_runs_and_a_torn_line_is_skipped(self) -> None:
        self.assertFalse(self.ledger.may_start("miner", MORNING).ok)
        self.assertTrue(self.ledger.over_budget("miner", MORNING))
        self.ledger.record("reviewer", MORNING, 5)
        with self.ledger.path.open("a", encoding="utf-8") as ledger:
            ledger.write('{"job": "reviewer", "start')
        self.assertEqual(self.ledger.spent("reviewer", MORNING), (1, 5.0, 0))


if __name__ == "__main__":
    unittest.main()

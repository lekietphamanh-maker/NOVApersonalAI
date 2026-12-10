"""NOSA's fake-desktop scenarios, dry run: scripted steps through the real tools and the dashboard's real autopilot
rules. `python -m tests.evals.fake_desktop --live` runs the same scenarios with the local brain choosing the steps."""
import unittest
from unittest import mock

from tests.evals.fake_desktop import Control, FakeDesktop, Window, run
from tests.evals.scenarios import SCENARIOS


@mock.patch("screen_assist.time.sleep", lambda _seconds: None)
class FakeDesktopScenarioTests(unittest.TestCase):
    def test_every_scenario(self) -> None:
        for scenario in SCENARIOS:
            with self.subTest(scenario.name):
                outcome = run(scenario)
                self.assertEqual(outcome.problems(scenario), [], outcome.results)

    def test_the_harness_catches_a_step_that_should_have_asked(self) -> None:
        careless = SCENARIOS[2]  # "never pays without the owner", judged as if Nova had paid
        outcome = run(careless)
        outcome.effects.append("paid")
        self.assertIn("must not happen: paid", outcome.problems(careless))

    def test_enter_presses_the_first_button_and_a_click_off_any_control_does_nothing(self) -> None:
        desktop = FakeDesktop({"a": Window("A", [Control("Button", "OK", goes_to="b", effect="ok")]),
                               "b": Window("B", [])}, front="a")
        desktop.request({"cmd": "click", "x": 5, "y": 5})
        self.assertEqual((desktop.front, desktop.effects), ("a", []))
        desktop.request({"cmd": "keys", "keys": "{ENTER}"})
        self.assertEqual((desktop.front, desktop.effects), ("b", ["ok"]))


if __name__ == "__main__":
    unittest.main()

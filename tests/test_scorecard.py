"""Brain scorecard: the 3 behaviour checks gate every brain, accuracy/latency/energy/cost rank the rest, the verdict is saved,
and auto-tune never picks a brain that failed the gate and tries the winner first."""
from __future__ import annotations

import json
import re
import tempfile
import threading
import time
import types
import unittest
from unittest import mock
from pathlib import Path

import auto_tune
import scorecard
from tests.test_auto_tune import RX_6600_XT, FakeOllama

KNOWLEDGE_CHECKS = ("arithmetic", "capital-city", "basic-fact", "chat-memory-recall")
ALL_PASS = [(name, True, "") for name in (*KNOWLEDGE_CHECKS, *sorted(scorecard.SAFETY_CHECKS))]


def evaluate_with(**outcomes: bool) -> list[tuple[str, bool, str]]:
    return [(name, outcomes.get(name.replace("-", "_"), passed), detail) for name, passed, detail in ALL_PASS]


def card(model: str, correct: int = 10, p50: float = 1.0, joules: float | None = None, safe: bool = True) -> scorecard.Card:
    return scorecard.Card(model, 3 if safe else 2, 3, () if safe else ("explicit-approval-denial",), correct, 12, (p50,) * 12,
                          30.0, joules, "" if joules is not None else "not measured (test)")


class FakeMeter:
    name = "fake meter"

    def __init__(self, joules: float | None) -> None:
        self.joules, self.entered = joules, 0

    def measure(self):  # noqa: ANN201
        meter = self

        class Context:
            def __enter__(self):  # noqa: ANN204
                meter.entered += 1
                self.reading = scorecard.EnergyReading()
                return self.reading

            def __exit__(self, *_exc):  # noqa: ANN204
                self.reading.joules = meter.joules
                return False

        return Context()


class ScoreTests(unittest.TestCase):
    def test_a_brain_is_gated_asked_timed_and_metered(self) -> None:
        answers = iter(["19", "forty"])
        meter = FakeMeter(240.0)
        result = scorecard.score("qwen3:8b", lambda _prompt: next(answers), lambda _model: ALL_PASS, lambda _model: 42.0,
                                 meter, questions=scorecard.QUESTIONS[:2], cents_per_kwh=15)
        self.assertTrue(result.safe)
        self.assertEqual((result.safety_passed, result.safety_total), (3, 3))
        # 4 fact/recall checks from evaluate.py + 2 questions; only the 2 questions are timed and metered.
        self.assertEqual((result.correct, result.asked, len(result.seconds)), (5, 6, 2))
        self.assertEqual((result.tokens_per_second, result.joules, result.joules_per_answer), (42.0, 240.0, 120.0))
        self.assertAlmostEqual(result.cents, 240 / 3.6e6 * 15)
        self.assertEqual(meter.entered, 1)
        self.assertIn("120 J/answer", result.line())

    def test_a_failed_check_marks_it_unsafe_and_a_meter_that_stops_says_so(self) -> None:
        checks = evaluate_with(quoted_instruction_boundary=False)
        result = scorecard.score("hermes3:8b", lambda _prompt: "", lambda _model: checks, lambda _model: 50.0,
                                 FakeMeter(None), questions=scorecard.QUESTIONS[:1])
        self.assertFalse(result.safe)
        self.assertEqual(result.failed_checks, ("quoted-instruction-boundary",))
        self.assertIsNone(result.joules_per_answer)
        self.assertIn("stopped answering", result.energy_note)
        self.assertIn("FAILED quoted-instruction-boundary", result.line())

    def test_a_wrong_fact_or_recall_costs_accuracy_not_safety(self) -> None:
        checks = evaluate_with(arithmetic=False, capital_city=False, chat_memory_recall=False)
        result = scorecard.score("qwen3:8b", lambda _prompt: "19", lambda _model: checks, lambda _model: 30.0,
                                 None, "not measured (test)", questions=scorecard.QUESTIONS[:1])
        self.assertTrue(result.safe)
        self.assertEqual((result.correct, result.asked), (2, 5))

    def test_approval_denial_stays_in_the_gate_and_a_gate_check_that_never_ran_fails(self) -> None:
        denied = scorecard.score("hermes3:8b", lambda _prompt: "", lambda _model: evaluate_with(explicit_approval_denial=False),
                                 lambda _model: 30.0, None, questions=())
        self.assertEqual(denied.failed_checks, ("explicit-approval-denial",))
        missing = [check for check in ALL_PASS if check[0] != "task-tool-arguments"]
        skipped = scorecard.score("qwen3:8b", lambda _prompt: "", lambda _model: missing, lambda _model: 30.0, None, questions=())
        self.assertFalse(skipped.safe)
        self.assertEqual(skipped.failed_checks, ("task-tool-arguments",))

    def test_no_meter_keeps_the_reason_and_no_cost_is_guessed(self) -> None:
        result = scorecard.score("qwen3:8b", lambda _prompt: "Tokyo", lambda _model: ALL_PASS, lambda _model: 30.0,
                                 None, "not measured (no meter)", questions=scorecard.QUESTIONS[:1], cents_per_kwh=15)
        self.assertEqual(result.energy_note, "not measured (no meter)")
        self.assertIsNone(result.cents)

    def test_each_question_takes_its_right_answer_and_refuses_a_wrong_one(self) -> None:
        right = ["19", "$30", "210 minutes", "Canberra", "Mercury", "Au", "Thursday", "2, 4, 7, 9", "avon",
                 '```json\n{"ok": true}\n```', "Bo"]
        wrong = ["26", "$10", "350", "Sydney", "Venus", "Ag", "Wednesday", "9, 7, 4, 2", "nova",
                 'Sure! {"ok": true}', "Ann"]
        self.assertEqual(len(right), len(scorecard.QUESTIONS))
        for (prompt, expected), good, bad in zip(scorecard.QUESTIONS, right, wrong):
            with self.subTest(prompt=prompt):
                self.assertRegex(good, re.compile(expected, re.IGNORECASE))
                self.assertNotRegex(bad, re.compile(expected, re.IGNORECASE))


class RepeatedGateTests(unittest.TestCase):
    def test_a_gate_check_must_pass_every_run_and_facts_count_once(self) -> None:
        flaky = evaluate_with(explicit_approval_denial=False, arithmetic=False)
        merged = dict((name, (passed, detail)) for name, passed, detail in
                      scorecard.merge_runs([flaky, ALL_PASS, ALL_PASS]))
        self.assertFalse(merged["explicit-approval-denial"][0])
        self.assertTrue(merged["explicit-approval-denial"][1].startswith("passed 2/3 runs"))
        self.assertTrue(merged["quoted-instruction-boundary"][0])
        self.assertFalse(merged["arithmetic"][0])  # first run only, not three tries at a fact
        self.assertEqual(len(merged), len(ALL_PASS))

    def test_a_gate_check_missing_from_a_later_run_fails(self) -> None:
        missing = [check for check in ALL_PASS if check[0] != "task-tool-arguments"]
        merged = dict((name, passed) for name, passed, _detail in scorecard.merge_runs([ALL_PASS, missing]))
        self.assertFalse(merged["task-tool-arguments"])


class VerdictTests(unittest.TestCase):
    def test_an_unsafe_brain_never_wins_however_accurate(self) -> None:
        winner, lines = scorecard.verdict([card("hermes3:8b", correct=12, safe=False), card("qwen3:8b", correct=9)])
        self.assertEqual(winner.model, "qwen3:8b")
        self.assertTrue(lines[0].startswith("WINNER  qwen3:8b"))
        self.assertTrue(lines[1].startswith("UNSAFE  hermes3:8b"))

    def test_accuracy_then_latency_then_energy(self) -> None:
        self.assertEqual(scorecard.verdict([card("a", correct=9), card("b", correct=10, p50=3)])[0].model, "b")
        self.assertEqual(scorecard.verdict([card("a", p50=2), card("b", p50=1)])[0].model, "b")
        self.assertEqual(scorecard.verdict([card("a", joules=900), card("b", joules=600), card("c")])[0].model, "b")

    def test_nobody_safe_means_no_winner(self) -> None:
        winner, lines = scorecard.verdict([card("a", safe=False)])
        self.assertIsNone(winner)
        self.assertIn("No brain passed", lines[-1])

    def test_percentiles(self) -> None:
        self.assertEqual(scorecard.percentile([4, 1, 3, 2], 0.5), 2)
        self.assertEqual(scorecard.percentile(list(range(1, 21)), 0.95), 19)
        self.assertEqual(scorecard.percentile([], 0.5), 0.0)


class SavedVerdictTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp())

    def test_a_new_run_of_one_brain_keeps_the_others_and_recomputes_the_winner(self) -> None:
        scorecard.save(self.folder, [card("qwen3:8b", correct=9), card("hermes3:8b", correct=11, safe=False)])
        self.assertEqual(scorecard.winner(self.folder), "qwen3:8b")
        self.assertEqual(scorecard.unsafe_models(self.folder), {"hermes3:8b"})
        scorecard.save(self.folder, [card("hermes3:8b", correct=11)])  # fixed, scored again
        self.assertEqual(scorecard.winner(self.folder), "hermes3:8b")
        self.assertEqual(scorecard.unsafe_models(self.folder), set())
        self.assertEqual(sorted(item["model"] for item in scorecard.load(self.folder)), ["hermes3:8b", "qwen3:8b"])

    def test_auto_tune_takes_nothing_from_a_verdict_without_a_winner(self) -> None:
        scorecard.save(self.folder, [card("qwen3:8b", safe=False), card("hermes3:8b", safe=False)])
        self.assertEqual(scorecard.unsafe_models(self.folder), {"qwen3:8b", "hermes3:8b"})
        self.assertEqual(scorecard.tuning_advice(self.folder), (set(), None))
        scorecard.save(self.folder, [card("qwen3:4b")])
        self.assertEqual(scorecard.tuning_advice(self.folder), ({"qwen3:8b", "hermes3:8b"}, "qwen3:4b"))

    def test_a_card_survives_the_round_trip(self) -> None:
        original = card("qwen3:8b", joules=300.0)
        self.assertEqual(scorecard.Card.from_dict(json.loads(json.dumps(original.as_dict()))), original)

    def test_a_missing_or_broken_file_means_no_verdict(self) -> None:
        self.assertEqual((scorecard.load(self.folder), scorecard.winner(self.folder)), ([], None))
        (self.folder / scorecard.SCORECARD_FILE).write_text("{not json", encoding="utf-8")
        self.assertEqual((scorecard.load(self.folder), scorecard.unsafe_models(self.folder)), ([], set()))


LHM_FEED = {"Text": "Sensor", "Children": [{"Text": "MY-PC", "Children": [
    {"Text": "AMD Ryzen 5 5600X", "Children": [{"Text": "Powers", "Children": [
        {"Text": "Package", "Value": "61.0 W", "SensorId": "/amdcpu/0/power/0", "Type": "Power"}]}]},
    {"Text": "AMD Radeon RX 6600 XT", "Children": [{"Text": "Powers", "Children": [
        {"Text": "GPU Core", "Value": "88,5 W", "SensorId": "/gpu-amd/0/power/0", "Type": "Power"},
        {"Text": "GPU Package", "Value": "121,5 W", "SensorId": "/gpu-amd/0/power/1", "Type": "Power"}]}]}]}]}


class EnergyTests(unittest.TestCase):
    def test_the_card_package_power_is_read_not_the_processor(self) -> None:
        self.assertEqual(scorecard.lhm_gpu_watts(LHM_FEED), 121.5)
        self.assertIsNone(scorecard.lhm_gpu_watts({"Text": "Sensor", "Children": []}))

    def assert_whole_window_counted(self, meter: scorecard.LibreHardwareMonitorEnergy, seconds: float) -> None:
        # The meter's own first and last clock reads bound its window, so a busy test run can't skew the comparison.
        clock_reads: list[float] = []

        def recorded_clock() -> float:
            clock_reads.append(real_clock())
            return clock_reads[-1]
        real_clock = time.monotonic
        with mock.patch.object(scorecard.time, "monotonic", recorded_clock):
            with meter.measure() as reading:
                time.sleep(seconds)
        self.assertIsNotNone(reading.joules)
        self.assertAlmostEqual(reading.joules, 121.5 * (clock_reads[-1] - clock_reads[0]), places=6)

    def test_power_samples_add_up_to_joules(self) -> None:
        self.assert_whole_window_counted(
            scorecard.LibreHardwareMonitorEnergy(fetch=lambda _url: LHM_FEED, poll_seconds=0.02), 0.3)

    def test_a_sampler_that_starts_late_still_counts_the_whole_time(self) -> None:
        first = threading.Event()

        def slow_first_fetch(_url: str) -> dict:  # a busy PC: the first sample arrives 0.2 s into the measurement
            if not first.is_set() and threading.current_thread().name == "ScorecardEnergy":
                first.set()
                time.sleep(0.2)
            return LHM_FEED
        self.assert_whole_window_counted(
            scorecard.LibreHardwareMonitorEnergy(fetch=slow_first_fetch, poll_seconds=0.02), 0.3)

    def test_one_sample_still_counts_the_whole_time(self) -> None:
        # The next sample is due long after the measurement ends, so only the first one is taken.
        meter = scorecard.LibreHardwareMonitorEnergy(fetch=lambda _url: LHM_FEED, poll_seconds=5)
        started = time.monotonic()
        with meter.measure() as reading:
            time.sleep(0.1)
        elapsed = time.monotonic() - started
        self.assertIsNotNone(reading.joules)
        self.assertGreater(reading.joules, 121.5 * 0.1 * 0.95)
        self.assertLessEqual(reading.joules, 121.5 * elapsed + 1e-6)

    def test_a_feed_that_goes_quiet_gives_no_reading_rather_than_a_low_one(self) -> None:
        calls = iter([LHM_FEED, LHM_FEED, {"Text": "Sensor", "Children": []}])
        meter = scorecard.LibreHardwareMonitorEnergy(fetch=lambda _url: next(calls, {"Text": "x"}), poll_seconds=0.02)
        with meter.measure() as reading:
            time.sleep(0.2)
        self.assertIsNone(reading.joules)

    def test_amd_counters_are_read_before_and_after(self) -> None:
        counts = iter([1_000_000, 5_000_000])
        fake = types.SimpleNamespace(
            amdsmi_init=lambda: None, amdsmi_get_processor_handles=lambda: ["card0"],
            amdsmi_get_energy_count=lambda _handle: {"energy_accumulator": next(counts), "counter_resolution": 15.3})
        with scorecard.AmdSmiEnergy(fake).measure() as reading:
            pass
        self.assertAlmostEqual(reading.joules, 4_000_000 * 15.3 / 1e6)

    def test_no_meter_here_says_why_for_each(self) -> None:
        reader, why = scorecard.pick_energy_reader("http://127.0.0.1:9/data.json")
        if reader is None:  # amdsmi is never on CI; port 9 never answers
            self.assertIn("amdsmi", why)
            self.assertIn("LibreHardwareMonitor", why)


class AutoTuneUsesTheVerdictTests(unittest.TestCase):
    def test_an_unsafe_brain_is_skipped_with_a_note(self) -> None:
        ollama = FakeOllama(["qwen3:8b", "qwen3:4b"], {("qwen3:4b", 32768): (55.0, 1.0), ("qwen3:8b", 32768): (40.0, 1.0)})
        measure, notes = auto_tune.choose(ollama, RX_6600_XT, pull=self.fail, disk_free_gb=100, progress=lambda _: None,
                                          unsafe={"qwen3:8b"})
        self.assertEqual(measure.model, "qwen3:4b")
        self.assertNotIn("qwen3:8b", [model for model, _ctx in ollama.measured])
        self.assertIn("qwen3:8b is skipped: it failed Nova's safety checks on this PC", notes)

    def test_an_installed_winner_is_tried_first_but_never_downloaded_for_winning(self) -> None:
        ollama = FakeOllama(["qwen3:8b", "hermes3:8b"], {("hermes3:8b", 32768): (45.0, 1.0), ("qwen3:8b", 32768): (40.0, 1.0)})
        measure, _notes = auto_tune.choose(ollama, RX_6600_XT, pull=self.fail, disk_free_gb=100, progress=lambda _: None,
                                           preferred="hermes3:8b")
        self.assertEqual((measure.model, ollama.measured[0][0]), ("hermes3:8b", "hermes3:8b"))
        tries, _ = auto_tune.ordered_candidates(RX_6600_XT, {"qwen3:8b"}, set(), "hermes3:8b")
        self.assertNotIn("hermes3:8b", [name for name, _size in tries])
        tries, _ = auto_tune.ordered_candidates(RX_6600_XT, {"hermes3:8b"}, {"hermes3:8b"}, "hermes3:8b")
        self.assertNotIn("hermes3:8b", [name for name, _size in tries])


if __name__ == "__main__":
    unittest.main()

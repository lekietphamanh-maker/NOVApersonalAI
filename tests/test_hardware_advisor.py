from __future__ import annotations

import unittest
from unittest import mock

from hardware_advisor import HardwareProfile, choose_model, community_speed, pick_best, recommend_model, upgrade_offer
from llmfit_speeds import SPEEDS


class HardwareAdvisorTests(unittest.TestCase):
    def setUp(self):
        self.profile = HardwareProfile("Windows", "AMD64", "CPU", 32, 20,
                                       [{"name": "GPU", "reported_vram_gib": 4}],
                                       "not confirmed", [])
        self.models = [
            {"name": "tiny:3b", "size": 2_000_000_000,
             "details": {"parameter_size": "3B", "quantization_level": "Q4_K_M"}},
            {"name": "mid:8b", "size": 5_500_000_000,
             "details": {"parameter_size": "8B", "quantization_level": "Q4_K_M"}},
            {"name": "huge:30b", "size": 20_000_000_000,
             "details": {"parameter_size": "30B", "quantization_level": "Q4_K_M"}},
        ]

    def test_selects_largest_fitting_installed_model(self):
        selected, ranked = pick_best({"models": self.models}, self.profile)
        self.assertEqual(selected["name"], "mid:8b")
        self.assertEqual(ranked[0]["name"], "huge:30b")

    def test_falls_back_to_smallest_installed_when_none_fit(self):
        low = HardwareProfile("Windows", "AMD64", "CPU", 8, 4, [], "unknown", [])
        selected, _ = pick_best({"models": self.models}, low)
        self.assertEqual(selected["name"], "tiny:3b")

    def test_known_upgrade_offer_needs_fit_and_storage(self):
        selected = {"name": "baseline:7b", "parameters_b": 7.6}
        offer = upgrade_offer(selected, {"baseline:7b"}, self.profile, free_disk_gib=20)
        self.assertEqual(offer["name"], "qwen3:8b")
        self.assertIsNone(upgrade_offer(selected, {"baseline:7b"}, self.profile, free_disk_gib=1))
        poor = HardwareProfile("Windows", "AMD64", "CPU", 8, 4, [], "unknown", [])
        self.assertIsNone(upgrade_offer(selected, {"baseline:7b"}, poor, free_disk_gib=20))


def pc(ram: float, vram: float | None = None) -> HardwareProfile:
    gpus = [{"name": "GPU", "reported_vram_gib": vram}] if vram is not None else []
    return HardwareProfile("Windows", "AMD64", "CPU", ram, ram / 2, gpus, "unknown", [])


class DesktopModelChoiceTests(unittest.TestCase):
    def test_model_size_follows_the_pc(self):
        self.assertEqual(recommend_model(pc(32, 8))[0], "qwen3:8b")     # RX 6600 XT, 32 GB
        self.assertEqual(recommend_model(pc(32, 16))[0], "qwen3:14b")
        self.assertEqual(recommend_model(pc(32))[0], "qwen3:8b")        # strong CPU-only desktop
        self.assertEqual(recommend_model(pc(16, 0.5))[0], "qwen3:4b")   # laptop with integrated graphics
        self.assertEqual(recommend_model(pc(16, 4))[0], "qwen3:4b")
        self.assertEqual(recommend_model(pc(8))[0], "qwen3:1.7b")
        self.assertIn("8 GB graphics card", recommend_model(pc(32, 8))[2])

    def test_auto_uses_the_closest_installed_model_until_the_download(self):
        choice = choose_model("auto", ["qwen3:8b"], pc(32, 16))
        self.assertEqual((choice.model, choice.recommended, choice.missing), ("qwen3:8b", "qwen3:14b", True))
        choice = choose_model("auto", ["qwen3:14b", "qwen3:1.7b"], pc(16, 4))
        self.assertEqual(choice.model, "qwen3:1.7b")                    # smaller first: bigger would be slow
        self.assertFalse(choose_model(None, ["qwen3:8b"], pc(32, 8)).missing)
        self.assertEqual(choose_model("auto", [], pc(32, 8)).model, "qwen3:8b")

    def test_a_model_picked_in_settings_wins(self):
        choice = choose_model("llama3.2:3b", ["llama3.2:3b"], pc(32, 16))
        self.assertEqual((choice.model, choice.missing), ("llama3.2:3b", False))



class CommunitySpeedTests(unittest.TestCase):
    """llmfit's community measurements (llmfit_speeds.py) are quoted only for this exact chip and model."""

    def test_a_measured_chip_and_model_is_quoted_with_its_run_count(self) -> None:
        mac = HardwareProfile("macOS", "arm64", "Apple M4", 16, 8, [{"name": "Apple M4 GPU (shares the RAM)",
                              "reported_vram_gib": 10, "unified": True}], "unknown", [])
        name, _size, reason = recommend_model(mac)
        speed, runs, chip = community_speed(mac, name)
        self.assertEqual((name, chip), ("qwen3:8b", "Apple M4 GPU (shares the RAM)"))
        self.assertGreater(speed, 0)
        self.assertIn(f"about {speed:g} tokens a second", reason)
        self.assertIn(f"({runs} run", reason)

    def test_an_unmeasured_chip_gets_no_number(self) -> None:
        radeon = HardwareProfile("Windows", "AMD64", "CPU", 32, 16, [{"name": "AMD Radeon RX 6600 XT",
                                 "reported_vram_gib": 8}], "unknown", [])
        self.assertIsNone(community_speed(radeon, "qwen3:8b"))
        self.assertNotIn("community", recommend_model(radeon)[2])

    def test_the_longest_matching_chip_name_wins(self) -> None:
        max_chip = HardwareProfile("macOS", "arm64", "Apple M1 Max", 32, 16, [{"name": "Apple M1 Max GPU",
                                   "reported_vram_gib": 24}], "unknown", [])
        with mock.patch.dict(SPEEDS, {"apple-m1": {"x": [10.0, 1]}, "apple-m1-max": {"x": [30.0, 2]}}, clear=True):
            self.assertEqual(community_speed(max_chip, "x"), (30.0, 2, "Apple M1 Max GPU"))

    def test_the_bundled_data_is_well_formed(self) -> None:
        self.assertGreater(len(SPEEDS), 10)
        for chip, models in SPEEDS.items():
            self.assertRegex(chip, r"^[a-z0-9-]+$")
            for speed, runs in models.values():
                self.assertGreater(speed, 0)
                self.assertGreaterEqual(runs, 1)


class PullRetryTests(unittest.TestCase):
    def test_a_server_hiccup_is_retried_but_a_missing_model_is_not(self) -> None:
        from unittest.mock import patch
        import hardware_advisor
        calls: list[int] = []

        def flaky(_base_url, _name, _progress):
            calls.append(1)
            if len(calls) < 3:
                raise RuntimeError("pull model manifest: 503: upstream connect error")
        with patch.object(hardware_advisor, "_pull_once", flaky), patch("time.sleep", lambda _seconds: None):
            hardware_advisor.pull_model("http://x", "m", lambda _text: None)
        self.assertEqual(len(calls), 3)
        calls.clear()

        def missing(_base_url, _name, _progress):
            calls.append(1)
            raise RuntimeError("pull model manifest: file does not exist")
        with patch.object(hardware_advisor, "_pull_once", missing), patch("time.sleep", lambda _seconds: None):
            with self.assertRaises(RuntimeError):
                hardware_advisor.pull_model("http://x", "m", lambda _text: None)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()

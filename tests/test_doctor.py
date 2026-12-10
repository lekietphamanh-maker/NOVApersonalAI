from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import doctor  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"


def answering(version: str = "0.12.3", models: list[str] | None = None):
    def get(url: str) -> dict:
        if url.endswith("/api/version"):
            return {"version": version}
        return {"models": [{"name": name} for name in (models or [])]}
    return get


def silent(_url: str) -> dict:
    raise OSError("connection refused")


class DoctorTests(unittest.TestCase):
    def test_a_healthy_pc_is_all_green_with_one_line_per_part(self) -> None:
        findings = doctor.run([
            ("brain", lambda: doctor.brain(OLLAMA, answering())),
            ("models", lambda: doctor.models(OLLAMA, "qwen3:8b", answering(models=["qwen3:8b", "llama3.2:3b"]))),
            ("mic", lambda: doctor.mic(lambda _module: True, lambda: [{"name": "USB Mic", "max_input_channels": 1}])),
            ("camera", lambda: doctor.camera(lambda _module: True)),
            ("helper", lambda: doctor.helper("win32", lambda _module: True)),
            ("disk", lambda: doctor.disk(Path("."), lambda _path: types.SimpleNamespace(free=200 * 1024 ** 3))),
            ("ports", lambda: doctor.ports([("HUD", "127.0.0.1", 8770, True)], lambda _host, _port: True)),
        ])
        text = doctor.report(findings)
        self.assertEqual([finding.state for finding in findings], [doctor.OK] * 7)
        self.assertEqual(len(text.splitlines()), 8)
        self.assertTrue(text.endswith("All green."))
        self.assertIn("Ollama 0.12.3", text)

    def test_ollama_down_fails_brain_and_models_with_what_to_do(self) -> None:
        self.assertEqual(doctor.brain(OLLAMA, silent).state, doctor.FAIL)
        self.assertIn("start Ollama", doctor.brain(OLLAMA, silent).detail)
        self.assertEqual(doctor.models(OLLAMA, "qwen3:8b", silent).state, doctor.FAIL)

    def test_a_missing_model_warns_and_names_it(self) -> None:
        finding = doctor.models(OLLAMA, "qwen3:8b", answering(models=["llama3.2:3b"]))
        self.assertEqual(finding.state, doctor.WARN)
        self.assertIn("qwen3:8b", finding.detail)

    def test_no_microphone_or_sound_library_fails(self) -> None:
        self.assertEqual(doctor.mic(lambda _module: True, lambda: [{"name": "Speakers", "max_input_channels": 0}]).state,
                         doctor.FAIL)
        self.assertEqual(doctor.mic(lambda _module: False).state, doctor.FAIL)

    def test_a_missing_sound_driver_is_named_not_a_crash(self) -> None:
        def no_portaudio() -> list:
            raise OSError("PortAudio library not found")
        finding = doctor.mic(lambda _module: True, no_portaudio)
        self.assertEqual(finding.state, doctor.FAIL)
        self.assertIn("sound driver missing", finding.detail)

    def test_the_camera_is_never_opened(self) -> None:
        finding = doctor.camera(lambda _module: True)
        self.assertEqual(finding.state, doctor.OK)
        self.assertIn("not opened", finding.detail)

    def test_low_disk_warns_then_fails(self) -> None:
        def free(gib: float):
            return lambda _path: types.SimpleNamespace(free=gib * 1024 ** 3)
        self.assertEqual(doctor.disk(Path("."), free(5)).state, doctor.WARN)
        self.assertEqual(doctor.disk(Path("."), free(1)).state, doctor.FAIL)

    def test_a_missing_data_folder_is_measured_on_its_nearest_parent(self) -> None:
        seen: list[Path] = []
        doctor.disk(Path(".") / "not" / "made" / "yet", lambda path: seen.append(path) or types.SimpleNamespace(free=50 * 1024 ** 3))
        self.assertTrue(seen[0].exists())

    def test_ports_fail_when_ours_is_down_and_warn_when_another_program_holds_one(self) -> None:
        self.assertEqual(doctor.ports([("HUD", "127.0.0.1", 8770, True)], lambda _host, _port: False).state, doctor.FAIL)
        taken = doctor.ports([("phone", "127.0.0.1", 8766, False)], lambda _host, _port: True)
        self.assertEqual(taken.state, doctor.WARN)
        self.assertIn("8766", taken.detail)

    def test_a_crashing_check_fails_its_own_line_only(self) -> None:
        def broken() -> doctor.Finding:
            raise RuntimeError("driver exploded")
        findings = doctor.run([("mic", broken), ("brain", lambda: doctor.brain(OLLAMA, answering()))])
        self.assertEqual([finding.state for finding in findings], [doctor.FAIL, doctor.OK])
        self.assertIn("driver exploded", findings[0].detail)
        self.assertIn("1 part need a look", doctor.report(findings))

    def test_the_helper_is_windows_only_for_now(self) -> None:
        self.assertEqual(doctor.helper("darwin").state, doctor.WARN)
        self.assertEqual(doctor.helper("win32", lambda _module: False).state, doctor.FAIL)


if __name__ == "__main__":
    unittest.main()

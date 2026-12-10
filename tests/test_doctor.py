from __future__ import annotations

import sys
import tempfile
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

    def test_the_start_check_names_the_first_failure_and_stays_quiet_on_warnings(self) -> None:
        fail = doctor.Finding("brain", doctor.FAIL, "Ollama isn't answering")
        warn = doctor.Finding("disk", doctor.WARN, "8 GB free")
        self.assertIsNone(doctor.startup_notice([warn, doctor.Finding("mic", doctor.OK, "1 input")]))
        notice = doctor.startup_notice([warn, fail, doctor.Finding("mic", doctor.FAIL, "no microphone")])
        self.assertIn("brain: Ollama isn't answering", notice)
        self.assertIn("(+1 more)", notice)

    def test_every_check_runs_on_this_real_machine_without_crashing(self) -> None:
        """The run the owner would do by hand, on each CI machine (Windows and macOS): real sound, camera,
        disk and port probes. A part may fail here (no Ollama, no microphone); a check may never crash."""
        with tempfile.TemporaryDirectory() as folder:
            findings = doctor.run(doctor.standard_probes("http://127.0.0.1:9", "", Path(folder), "test",
                                                         [("HUD", "127.0.0.1", 9, True)]))
        self.assertEqual([part for part, _ in doctor.standard_probes("", "", Path(), "", [])],
                         [finding.part for finding in findings])
        self.assertFalse([finding.line() for finding in findings if "check crashed" in finding.detail])
        self.assertTrue(doctor.report(findings).endswith("need a look."))


def doctor_app(probes: list):  # noqa: ANN201
    """Just enough of the dashboard to run its doctor: a queue for events, findings from `probes`."""
    import queue
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.modules["tkinter"] = types.SimpleNamespace(Tk=object, TclError=Exception)
    import dashboard

    app = types.SimpleNamespace(events=queue.Queue(), agent=types.SimpleNamespace(base_url=OLLAMA, model="m"),
                                gestures=types.SimpleNamespace(running=False),
                                analytics=types.SimpleNamespace(capture=lambda *_args: None))
    app._update = lambda **_changes: None
    app._doctor_ports = lambda: []
    app._doctor_online = lambda: doctor.Finding("online", doctor.OK, "off")
    app._backup_folder = lambda: Path(tempfile.gettempdir()) / "no-vault-here"
    app._run_doctor = dashboard.AlfredApp._run_doctor.__get__(app)
    original = doctor.standard_probes
    doctor.standard_probes = lambda *_args, **_kwargs: probes
    return app, lambda: setattr(doctor, "standard_probes", original)


class DoctorAtStartTests(unittest.TestCase):
    def test_a_failure_at_start_raises_a_toast_with_check_again(self) -> None:
        app, restore = doctor_app([("brain", lambda: doctor.Finding("brain", doctor.FAIL, "Ollama isn't answering"))])
        self.addCleanup(restore)
        app._run_doctor(at_start=True)
        kind, (text, tone, action) = app.events.get_nowait()
        self.assertEqual((kind, tone, action["name"]), ("toast", "warn", "doctor"))
        self.assertIn("Ollama isn't answering", text)

    def test_all_green_at_start_and_a_run_from_settings_raise_no_toast(self) -> None:
        app, restore = doctor_app([("brain", lambda: doctor.Finding("brain", doctor.FAIL, "down"))])
        self.addCleanup(restore)
        app._run_doctor()  # the owner pressed Doctor: the list in Settings is the answer
        self.assertTrue(app.events.empty())
        doctor.standard_probes = lambda *_args, **_kwargs: [("disk", lambda: doctor.Finding("disk", doctor.WARN, "8 GB"))]
        app._run_doctor(at_start=True)
        self.assertTrue(app.events.empty())


if __name__ == "__main__":
    unittest.main()

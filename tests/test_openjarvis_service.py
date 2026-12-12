import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import openjarvis_service as oj


def _installed(root: Path, platform: str = sys.platform) -> oj.Paths:
    paths = oj.Paths(root)
    jarvis = paths.jarvis(platform)
    jarvis.parent.mkdir(parents=True)
    jarvis.write_text("")
    paths.marker.write_text(json.dumps({"version": oj.PIN_VERSION}))
    return paths


class FakeProcess:
    pid = 4242

    def __init__(self, arguments, **options):
        self.arguments, self.options, self.code = arguments, options, None

    def poll(self):
        return self.code

    def terminate(self):
        self.code = 0

    def wait(self, timeout=None):
        return self.code


def service_for_test(*arguments, **options):
    """A Service that never registers a stop at exit (its fake pid would be killed for real on Windows)."""
    options.setdefault("tailscale", lambda: {"100.101.102.103"})
    return oj.Service(*arguments, on_exit=lambda stop: None, **options)


class Binding(unittest.TestCase):
    def test_only_this_pc_and_tailscale_may_reach_it(self):
        for host in ("127.0.0.1", "::1", "100.101.102.103", "fd7a:115c:a1e0::1"):
            self.assertTrue(oj.bind_allowed(host), host)
        for host in ("0.0.0.0", "192.168.1.20", "10.0.0.5", "8.8.8.8", "::", "my-pc.local", "localhost", ""):
            self.assertFalse(oj.bind_allowed(host), host)

    def test_a_carrier_address_that_isnt_this_pcs_tailscale_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            service = service_for_test(_installed(Path(folder)), popen=FakeProcess, environ={}, key=lambda: "k",
                                       tailscale=lambda: {"100.101.102.103"})
            with self.assertRaisesRegex(ValueError, "Tailscale"):
                service.start("100.64.0.1")
            self.assertFalse(service.running())
        self.assertEqual(oj.tailscale_addresses(lambda *a, **k: SimpleNamespace(returncode=0, stdout="100.1.2.3\nfd7a:115c:a1e0::5\n")),
                         {"100.1.2.3", "fd7a:115c:a1e0::5"})
        self.assertEqual(oj.tailscale_addresses(lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError())), set())

    def test_a_refused_address_never_starts_it(self):
        with tempfile.TemporaryDirectory() as folder:
            started = []
            service = service_for_test(_installed(Path(folder)), popen=lambda *a, **k: started.append(a), environ={}, key=lambda: "k")
            with self.assertRaises(ValueError):
                service.start("0.0.0.0")
            self.assertEqual(started, [])


class LockedDown(unittest.TestCase):
    def test_the_config_turns_analytics_off_and_has_no_miner(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = oj.Paths(Path(folder))
            paths.home.mkdir(parents=True)
            paths.config.write_text("[analytics]\nenabled = true\n[mining]\nprovider = \"x\"\n")
            oj.write_config(paths)
            import tomllib
            config = tomllib.loads(paths.config.read_text())
            self.assertIs(config["analytics"]["enabled"], False)
            self.assertNotIn("mining", config)

    def test_the_environment_drops_inherited_settings_and_forces_the_safe_ones(self):
        paths = oj.Paths(Path("root"))
        env = oj.service_env({"PATH": "p", "OPENJARVIS_CONFIG": "elsewhere.toml", "NIM_API_KEY": "nv", "nim_host": "x",
                              "OPENJARVIS_NO_UPDATE_CHECK": "0", "OLLAMA_HOST": "http://203.0.113.9:11434",
                              "PYTHONPATH": "C:/nova", "PYTHONHOME": "C:/py314", "VIRTUAL_ENV": "C:/nova/.venv",
                              "PIP_INDEX_URL": "https://mirror.example"}, paths, "secret")
        for gone in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PIP_INDEX_URL"):
            self.assertNotIn(gone, env)
        self.assertEqual(env["OLLAMA_HOST"], oj.LOCAL_OLLAMA)
        self.assertEqual(env["HF_HUB_DISABLE_TELEMETRY"], "1")
        self.assertEqual(env["DO_NOT_TRACK"], "1")
        self.assertEqual(env["PATH"], "p")
        self.assertNotIn("NIM_API_KEY", env)
        self.assertNotIn("nim_host", env)
        self.assertEqual(env["OPENJARVIS_CONFIG"], str(paths.config))
        self.assertEqual(env["OPENJARVIS_NO_UPDATE_CHECK"], "1")
        self.assertEqual(env["OPENJARVIS_API_KEY"], "secret")
        self.assertEqual(env["NIM_HOST"], oj.CLOSED_LOCAL_URL)

    def test_start_runs_the_pinned_server_with_its_key_on_this_pc(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = _installed(Path(folder))
            launched = []
            service = service_for_test(paths, popen=lambda a, **k: launched.append(FakeProcess(a, **k)) or launched[-1],
                                 environ={"OPENJARVIS_CONFIG": "evil.toml"}, key=lambda: "k123")
            service.start()
            process = launched[0]
            self.assertEqual(process.arguments[1:], ["serve", "--host", "127.0.0.1", "--port", str(oj.DEFAULT_PORT),
                                                     "--engine", "ollama"])
            self.assertEqual(process.options["env"]["OPENJARVIS_API_KEY"], "k123")
            self.assertEqual(process.options["env"]["OPENJARVIS_CONFIG"], str(paths.config))
            self.assertIn("enabled = false", paths.config.read_text())
            self.assertTrue(service.running())
            service.start()
            self.assertEqual(len(launched), 1, "a running service isn't started twice")
            with self.assertRaisesRegex(RuntimeError, "already running"):
                service.start("100.101.102.103")
            self.assertEqual(service.brain(), {"provider": "custom", "base_url": f"http://127.0.0.1:{oj.DEFAULT_PORT}/v1",
                                               "api_key": "k123"})
            service.stop()
            self.assertFalse(service.running())

    def test_a_web_page_that_came_back_is_deleted_before_start(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = _installed(Path(folder))
            static = paths.venv / "Lib/site-packages/openjarvis/server/static"
            static.mkdir(parents=True)
            service_for_test(paths, popen=FakeProcess, environ={}, key=lambda: "k").start()
            self.assertFalse(static.exists())

    def test_stop_on_windows_ends_the_whole_process_tree(self):
        with tempfile.TemporaryDirectory() as folder:
            service = service_for_test(_installed(Path(folder)), popen=FakeProcess, environ={}, key=lambda: "k")
            service.start()
            process, killed = service._process, []
            service.stop(run=lambda arguments, **options: killed.append(arguments) or setattr(process, "code", 1),
                         platform="win32")
            self.assertEqual(killed, [["taskkill", "/T", "/F", "/PID", "4242"]])
            self.assertFalse(service.running())

    def test_the_key_is_read_once_per_service(self):
        reads = []
        service = service_for_test(oj.Paths(Path("r")), key=lambda: reads.append(1) or f"key{len(reads)}")
        self.assertEqual({service.key(), service.brain()["api_key"], service.key()}, {"key1"})
        self.assertEqual(len(reads), 1)

    def test_it_wont_start_another_version(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = _installed(Path(folder))
            paths.marker.write_text(json.dumps({"version": "1.0.5"}))
            with self.assertRaises(RuntimeError):
                service_for_test(paths, popen=FakeProcess, environ={}, key=lambda: "k").start()

    def test_the_key_is_made_once_and_kept(self):
        store = {}
        first = oj.api_key(store.get, store.__setitem__)
        self.assertGreaterEqual(len(first), 32)
        self.assertEqual(oj.api_key(store.get, store.__setitem__), first)

    def test_ready_asks_with_the_key(self):
        seen = []

        class Reply:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        service = service_for_test(oj.Paths(Path("r")), key=lambda: "k9")
        self.assertFalse(service.ready(lambda request, timeout: seen.append(request) or Reply()))
        self.assertEqual(seen, [], "nothing is asked (with the key) before our own process runs")
        service._process = FakeProcess([])
        self.assertTrue(service.ready(lambda request, timeout: seen.append(request) or Reply()))
        self.assertEqual(seen[0].full_url, f"http://127.0.0.1:{oj.DEFAULT_PORT}/v1/models")
        self.assertEqual(seen[0].get_header("Authorization"), "Bearer k9")
        self.assertFalse(service.ready(lambda request, timeout: (_ for _ in ()).throw(OSError("refused"))))


class Install(unittest.TestCase):
    def _run_that_downloads(self, paths: oj.Paths, wheel_bytes: bytes, calls: list):
        def run(arguments, **options):
            calls.append(arguments)
            if "download" in arguments:
                paths.downloads.mkdir(parents=True, exist_ok=True)
                (paths.downloads / oj.PIN_WHEEL).write_bytes(wheel_bytes)
            if arguments[-1].endswith("[server]"):
                static = paths.venv / "lib/python3.13/site-packages/openjarvis/server/static"
                static.mkdir(parents=True)
                (static / "index.html").write_text("leaderboard")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return run

    def test_a_download_that_doesnt_match_the_checked_wheel_isnt_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            paths, calls = oj.Paths(Path(folder)), []
            with self.assertRaisesRegex(RuntimeError, "doesn't match"):
                oj.install(lambda _: None, paths, self._run_that_downloads(paths, b"tampered", calls), ["python3.13"])
            self.assertFalse(any(c[-1].endswith("[server]") for c in calls))
            self.assertFalse(paths.marker.exists())

    def test_install_pins_the_version_and_deletes_the_web_page(self):
        with tempfile.TemporaryDirectory() as folder:
            paths, calls = oj.Paths(Path(folder)), []
            with mock.patch.object(oj, "PIN_WHEEL_SHA256", hashlib.sha256(b"wheel").hexdigest()):
                oj.install(lambda _: None, paths, self._run_that_downloads(paths, b"wheel", calls), ["python3.13"])
            self.assertEqual(calls[0][:3], ["python3.13", "-m", "venv"])
            self.assertIn(f"openjarvis=={oj.PIN_VERSION}", calls[1])
            self.assertIn("--isolated", calls[1], "the owner's pip settings can't swap the index")
            self.assertEqual(list(paths.venv.glob("**/server/static")), [])
            self.assertEqual(oj.installed_version(paths), oj.PIN_VERSION)

    def test_python_313_is_found_per_system(self):
        self.assertEqual(oj.find_python313(lambda name: "C:/py.exe" if name == "py" else None, "win32"), ["py", "-3.13"])
        self.assertEqual(oj.find_python313(lambda name: "/usr/bin/python3.13" if name == "python3.13" else None, "darwin"),
                         ["/usr/bin/python3.13"])
        self.assertIsNone(oj.find_python313(lambda name: None, "darwin"))


if __name__ == "__main__":
    unittest.main()

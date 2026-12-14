"""NOSA auto mode end to end, with real git and stand-ins for Claude Code and the slow gates: work found, written in a
worktree of the live Nova, judged, and put in (or left as a proposal, with the reason); a copied MIT source gets its
license recorded; a GPL source shows the writer only its README. Plus the finder, phone alerts and the supervisor."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import failure_notes
import nosa_alerts
import nosa_auto
import nosa_autorun
import nosa_finder
import nosa_live
import nosa_policy
from nosa_license import Source
from tests.test_nosa_auto import git, make_data, make_live

NOW = datetime(2026, 12, 14, 3, 30)


def make_vault(requests: str = "- Make the volume step 10\n") -> Path:
    vault = Path(tempfile.mkdtemp())
    (vault / "selfcoding").mkdir()
    (vault / "selfcoding" / "requests.md").write_text(requests, encoding="utf-8")
    return vault


def make_source(license_name: str) -> Path:
    repo = Path(tempfile.mkdtemp())
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# Smooth audio\nA rolling average for volume.\n", encoding="utf-8")
    (repo / "audio.py").write_text("def smooth(values):\n    return values\n", encoding="utf-8")
    (repo / "LICENSE").write_text(f"{license_name} License text\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "start")
    return repo


class Recorder:
    def __init__(self, edits: dict[str, str]) -> None:
        self.edits, self.saw = edits, []

    def __call__(self, text: str, folder: Path) -> str:
        source = folder / nosa_autorun.SOURCE_FOLDER
        self.saw = sorted(path.name for path in source.iterdir()) if source.is_dir() else []
        self.text = text
        for name, content in self.edits.items():
            (folder / name).write_text(content, encoding="utf-8")
        return "Changed it.\nAsked for."


def passing(_work, _fetched):  # noqa: ANN001, ANN201
    return [("everything", lambda folder, changed: (True, "fine"))]


def failing(_work, _fetched):  # noqa: ANN001, ANN201
    return [("sandbox", lambda folder, changed: (False, "new behaviour: network: evil.net"))]


def write_policy(vault: Path, policy: dict) -> None:
    (vault / "auto").mkdir(parents=True, exist_ok=True)
    (vault / "auto" / "policy.json").write_text(json.dumps(policy), encoding="utf-8")


class PolicyTests(unittest.TestCase):
    """Keith's defaults: nothing goes live without his approval, and nothing from outside becomes work."""

    def setUp(self) -> None:
        self.live, self.vault, self.data = make_live(), make_vault(), make_data()
        self.restarts: list[bool] = []

    def run_once(self, **options) -> str:  # noqa: ANN003
        return nosa_autorun.run(self.live, self.vault, self.data, Recorder({"music.py": "VOLUME = 5\nSTEP = 10\n"}),
                                passing, NOW, alert=lambda _line: None, restart=lambda: self.restarts.append(True),
                                **options)

    def test_a_passing_change_waits_for_approval_named_by_its_exact_diff(self) -> None:
        before = nosa_auto.git(self.live, "rev-parse", "HEAD").strip()
        music = (self.live / "music.py").read_text(encoding="utf-8")
        self.run_once()
        self.assertEqual(before, nosa_auto.git(self.live, "rev-parse", "HEAD").strip())
        self.assertEqual(music, (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertEqual([], self.restarts)
        self.assertEqual([], nosa_auto.AutoLedger(self.vault).entries())
        changelog = (self.vault / "auto" / "changelog.md").read_text(encoding="utf-8")
        found = re.search(r"waiting for your approval: diff sha256 ([0-9a-f]{64}) on base ([0-9a-f]{40}) "
                          r"\(branch (\S+)\)", changelog)
        self.assertIsNotNone(found, changelog)
        self.assertEqual(before, found.group(2))
        self.assertEqual(nosa_autorun.diff_sha256(self.live, found.group(3)), found.group(1))

    def test_outside_work_is_off_by_default(self) -> None:
        nosa_finder.queue_iwt(self.vault, {"id": "iwt1", "title": "Smooth audio", "detail": "Add smoothing."})
        asked: list[str] = []
        fetch = lambda url, body: asked.append(url) or {}  # noqa: E731
        work = nosa_autorun.gather_work(self.vault, self.data, "numpy==1.0\n", fetch)
        self.assertEqual(["owner"], [item.task.source for item in work])
        self.assertEqual([], asked)
        self.assertIn("IWT is off", self.run_once(only_iwt=True))

    def test_a_broken_or_unknown_policy_falls_back_to_the_safe_defaults(self) -> None:
        for text in ("{not json", '["automatic"]', '{"approval": "Automatic", "third_party": "yes", "reviewer": 1}'):
            (self.vault / "auto").mkdir(parents=True, exist_ok=True)
            (self.vault / "auto" / "policy.json").write_text(text, encoding="utf-8")
            self.assertEqual(nosa_policy.Policy(), nosa_policy.load(self.vault), text)
        write_policy(self.vault, {"approval": "automatic", "third_party": True, "reviewer": True})
        self.assertEqual(nosa_policy.Policy(False, True, True), nosa_policy.load(self.vault))


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.live, self.vault, self.data = make_live(), make_vault(), make_data()
        self.alerts: list[str] = []
        self.restarts: list[bool] = []
        # These tests cover the automatic mode Keith can still choose; PolicyTests cover the defaults.
        write_policy(self.vault, {"approval": "automatic", "third_party": True})

    def run_once(self, writer, judges=passing, **options) -> str:  # noqa: ANN001
        return nosa_autorun.run(self.live, self.vault, self.data, writer, judges, NOW, alert=self.alerts.append,
                                restart=lambda: self.restarts.append(True), **options)

    def test_a_passing_change_goes_into_the_live_nova_and_nova_restarts(self) -> None:
        line = self.run_once(Recorder({"music.py": "VOLUME = 5\nSTEP = 10\n"}))
        self.assertIn("added to the live Nova", line)
        self.assertEqual("VOLUME = 5\nSTEP = 10\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertEqual([True], self.restarts)
        self.assertIn("Added to Nova", self.alerts[0])
        self.assertEqual(1, len(nosa_auto.AutoLedger(self.vault).watching()))
        proposal = next((self.vault / "auto" / "proposals").iterdir()).read_text(encoding="utf-8")
        self.assertIn("Mode: auto: added to the live Nova", proposal)
        self.assertIn("nothing to do", self.run_once(Recorder({})))  # done work isn't redone

    def test_a_gate_failure_leaves_the_live_nova_alone(self) -> None:
        line = self.run_once(Recorder({"music.py": "STEP = 10\n"}), failing)
        self.assertIn("rejected by a gate", line)
        self.assertEqual("VOLUME = 5\nSTEP = 1\n", (self.live / "music.py").read_text(encoding="utf-8"))
        self.assertEqual([], self.restarts)

    def test_paused_or_too_big_stays_a_proposal(self) -> None:
        nosa_auto.pause(self.vault, "stopped by you")
        self.assertIn("left as a proposal: auto mode is paused", self.run_once(Recorder({"music.py": "STEP = 10\n"})))
        nosa_auto.resume(self.vault)
        self.vault = make_vault("- Rewrite music\n")
        write_policy(self.vault, {"approval": "automatic", "third_party": True})
        big = "\n".join(f"LINE_{n} = {n}" for n in range(nosa_autorun.MAX_AUTO_LINES + 5)) + "\n"
        self.assertIn("over auto mode's", self.run_once(Recorder({"music.py": big})))

    def test_an_mit_source_is_given_whole_and_its_license_recorded(self) -> None:
        source = make_source("MIT")
        commit = git(source, "rev-parse", "HEAD").strip()
        self.vault = make_vault("")
        write_policy(self.vault, {"approval": "automatic", "third_party": True})
        nosa_finder.queue_iwt(self.vault, {"id": "iwt1", "title": "Smooth audio", "detail": "Add smoothing.",
                                           "source": {"url": str(source), "commit": commit, "spdx": "MIT"}})
        writer = Recorder({"music.py": "VOLUME = 5\nSTEP = 1\n# smoothing\n"})
        line = self.run_once(writer)
        self.assertIn("added", line)
        self.assertEqual(["LICENSE", "README.md", "audio.py"], writer.saw)
        license_file = self.live / Source(str(source), commit, "MIT").license_file()
        self.assertTrue(license_file.is_file())
        entry = nosa_auto.AutoLedger(self.vault).entries()[0]
        self.assertEqual(git(self.live, "rev-parse", "HEAD").strip(), entry.after)
        self.assertEqual([], json.loads((self.vault / nosa_finder.IWT_QUEUE).read_text(encoding="utf-8")))
        self.assertEqual("", git(self.live, "status", "--porcelain"))

    def test_a_gpl_source_shows_only_its_readme(self) -> None:
        source = make_source("GPL")
        self.vault = make_vault("")
        write_policy(self.vault, {"approval": "automatic", "third_party": True})
        nosa_finder.queue_iwt(self.vault, {"id": "iwt2", "title": "Smooth audio", "detail": "Add smoothing.",
                                           "source": {"url": str(source), "commit": "", "spdx": "GPL-3.0"}})
        writer = Recorder({"music.py": "VOLUME = 5\nSTEP = 2\n"})
        self.run_once(writer, only_iwt=True)
        self.assertEqual(["README.md"], writer.saw)
        self.assertIn("ideas only", writer.text)
        self.assertFalse((self.live / "licenses").exists())


class FinderTests(unittest.TestCase):
    def test_failure_notes_become_tasks_most_frequent_first(self) -> None:
        data = Path(tempfile.mkdtemp())
        for request in ("weather in hanoi", "open obs", "open obs"):
            failure_notes.note(data, request, "Nova said she couldn't do it")
        tasks = nosa_finder.failure_tasks(data)
        self.assertEqual(["Failed: open obs", "Failed: weather in hanoi"], [work.task.title for work in tasks])
        self.assertIn("2 time(s)", tasks[0].task.detail)

    def test_an_advisory_becomes_a_pin_update_to_the_first_fix(self) -> None:
        def fetch(url: str, body: dict | None) -> dict:
            if body is not None:
                return {"results": [{"vulns": [{"id": "GHSA-1"}]}, {}]}
            return {"affected": [{"package": {"name": "pypdf", "ecosystem": "PyPI"},
                                  "ranges": [{"events": [{"introduced": "0"}, {"fixed": "6.18.1"}, {"fixed": "6.20.0"}]}]}]}
        tasks = nosa_finder.advisory_tasks("pypdf==6.17.0\nnumpy>=2.0\nqrcode==8.2  # qr\n", fetch)
        self.assertEqual(1, len(tasks))
        self.assertIn("pypdf==6.18.1", tasks[0].task.detail)
        self.assertNotIn("numpy", tasks[0].task.detail)


class AlertAndSupervisorTests(unittest.TestCase):
    def test_a_phone_alert_goes_to_the_paired_owner_only(self) -> None:
        data = Path(tempfile.mkdtemp())
        sent: list[tuple] = []

        class Bot:
            def __init__(self, token: str) -> None:
                self.token = token

            def call(self, method: str, params: dict) -> None:
                sent.append((self.token, method, params))
        nosa_alerts.phone_alert(data, token=lambda: "t", bot=Bot)("hello")
        self.assertEqual([], sent)  # nobody paired yet
        (data / "alfred_settings.json").write_text(json.dumps({"telegram": {"owner": {"user_id": 7, "chat_id": 70}}}),
                                                   encoding="utf-8")
        nosa_alerts.phone_alert(data, token=lambda: "t", bot=Bot)("rolled back")
        self.assertEqual([("t", "sendMessage", {"chat_id": 70, "text": "NOSA: rolled back"})], sent)

    def test_the_supervisor_restarts_on_request_and_after_a_crash_but_not_after_a_close(self) -> None:
        class Process:
            def __init__(self, code: int | None = None) -> None:
                self.code = code

            def poll(self) -> int | None:
                return self.code

            def terminate(self) -> None:
                self.code = 0

            def wait(self, timeout: float) -> int:
                return 0
        started: list[Process] = []

        def popen(command, cwd, env):  # noqa: ANN001, ANN202
            self.assertIn("HTTPS_PROXY", env)
            started.append(Process())
            return started[-1]
        vault = Path(tempfile.mkdtemp())
        supervisor = nosa_live.Supervisor(Path("/live"), vault, Path(tempfile.mkdtemp()), "python", 8899, popen, lambda: NOW)
        supervisor.start_nova()
        nosa_live.request_restart(vault)
        self.assertTrue(supervisor.step())
        self.assertEqual(2, len(started))
        started[-1].code = 1
        self.assertTrue(supervisor.step())
        self.assertEqual(3, len(started))
        started[-1].code = 0
        self.assertFalse(supervisor.step())


if __name__ == "__main__":
    unittest.main()

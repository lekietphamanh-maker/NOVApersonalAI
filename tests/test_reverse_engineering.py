"""Reverse engineering with REA: the pinned MCP server, Node's version, the Claude Code call, the report going to
outputs/ and the Library, and the tool asking first."""
from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

import reverse_engineering as rea
from tools import execute_tool


BLUEPRINT = {"parts": [{"id": "ui", "name": "Window", "kind": "ui", "summary": "Electron renderer", "findings": ["React 19"]},
                       {"id": "core", "name": "Sync engine", "kind": "logic", "summary": "Rust", "findings": []},
                       {"id": "bad"}],
             "links": [{"from": "ui", "to": "core", "label": "IPC"}, {"from": "ui", "to": "nowhere"}]}


class BlueprintTests(unittest.TestCase):
    def test_the_blueprint_is_split_from_the_report_and_checked(self) -> None:
        report, plan = rea.blueprint("# App\nText.\n\n```json\n" + json.dumps(BLUEPRINT) + "\n```\n")
        self.assertEqual(report, "# App\nText.")
        self.assertEqual([part["id"] for part in plan["parts"]], ["ui", "core"])  # a part without a name can't be drawn
        self.assertEqual(plan["links"], [{"from": "ui", "to": "core", "label": "IPC"}])  # the link to nowhere went
        self.assertEqual(rea.blueprint("No block here."), ("No block here.", {"parts": [], "links": []}))

    def test_progress_lines_come_from_tool_calls(self) -> None:
        event = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Looking"},
                 {"type": "tool_use", "name": "mcp__rea__strings", "input": {"path": "C:/Apps/Thing.exe", "min": 4}}]}}
        self.assertEqual(rea.progress_line(event), "strings: C:/Apps/Thing.exe")
        self.assertEqual(rea.progress_line({"type": "result", "result": "x"}), "")

    def test_the_stream_gives_the_report_and_the_steps(self) -> None:
        stream = "\n".join(json.dumps(event) for event in (
            {"type": "system", "subtype": "init"},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "a.js"}}]}},
            {"type": "result", "result": "The report."}))
        steps: list = []
        report = rea.run("x", "", Path(tempfile.mkdtemp()), "claude",
                         lambda arguments, **options: subprocess.CompletedProcess(arguments, 0, stream, ""), steps.append)
        self.assertEqual((report, steps), ("The report.", ["Read: a.js"]))


class LiveTests(unittest.TestCase):
    def test_steps_arrive_while_it_runs_and_a_hang_is_stopped(self) -> None:
        import sys
        script = ("import json, sys; sys.stdin.read(); "
                  "print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Grep', "
                  "'input': {'pattern': 'token'}}]}}), flush=True); print(json.dumps({'type': 'result', 'result': 'ok'}))")
        steps: list = []
        result = rea._live([sys.executable, "-c", script], input="task", progress=steps.append, timeout=20,
                           capture_output=True, text=True)
        self.assertEqual((result.returncode, steps), (0, ["Grep: token"]))
        self.assertIn('"result": "ok"', result.stdout)
        with self.assertRaises(subprocess.TimeoutExpired):
            rea._live([sys.executable, "-c", "import time; time.sleep(30)"], input="", progress=steps.append, timeout=1,
                      text=True)


class SetupTests(unittest.TestCase):
    def test_rea_is_pinned_and_started_the_windows_way(self) -> None:
        self.assertEqual(rea.mcp_config("win32"), {"mcpServers": {"rea": {"command": "cmd",
                         "args": ["/c", "npx", "-y", "rea-agents@6.9.0", "mcp"]}}})
        self.assertEqual(rea.mcp_config("linux")["mcpServers"]["rea"]["command"], "npx")

    def test_node_must_be_new_enough(self) -> None:
        for version, ok in (((22, 23, 4), True), ((22, 22, 0), False), ((23, 5, 0), False), ((24, 22, 1), True),
                            ((24, 1, 0), False), ((26, 12, 1), True), ((27, 0, 0), True), (None, False)):
            self.assertEqual(rea.node_ok(version), ok, version)

    def test_target_names(self) -> None:
        self.assertEqual(rea.target_name(r"C:\\Program Files\\Spotify\\Spotify.exe"), "Spotify.exe")
        self.assertEqual(rea.target_name("https://example.com/app/"), "app")


class RunTests(unittest.TestCase):
    def test_claude_code_gets_only_rea_and_reading_tools(self) -> None:
        seen: dict = {}

        def runner(arguments, **options):
            seen.update(arguments=arguments, options=options,
                        config=json.loads(Path(arguments[arguments.index("--mcp-config") + 1]).read_text()))
            return subprocess.CompletedProcess(arguments, 0, "It's an Electron app.\nMain parts: …", "")
        folder = Path(tempfile.mkdtemp()) / "job"
        report = rea.run("C:/Apps/Thing", "how sync works", folder, "claude", runner)
        self.assertTrue(report.startswith("It's an Electron app."))
        arguments = seen["arguments"]
        self.assertEqual(arguments[arguments.index("--allowedTools") + 1], "mcp__rea,Read,Glob,Grep,WebSearch,WebFetch")
        self.assertIn("--strict-mcp-config", arguments)
        self.assertIn("rea-agents@6.9.0", json.dumps(seen["config"]))
        self.assertIn("Target: C:/Apps/Thing", seen["options"]["input"])
        self.assertIn("Don't change, patch or bypass anything", seen["options"]["input"])
        self.assertNotIn("ANTHROPIC_API_KEY", seen["options"]["env"])

    def test_a_finished_job_files_its_report(self) -> None:
        saved, filed, told = [], [], []
        done = threading.Event()
        events: list = []
        job = rea.ReverseEngineering(save=lambda title, text: saved.append((title, text)) or Path("outputs/2026 RE.md"),
                                     library=lambda title, note: filed.append((title, note)),
                                     done=lambda title, result, ok: told.append((title, result, ok)),
                                     workspace=Path(tempfile.mkdtemp()), command=lambda: "claude", node=lambda: (24, 22, 1),
                                     notify=lambda event, data: events.append((event, data)) or (
                                         event == "rea_job" and data["job"]["status"] != "running" and done.set()))
        original = rea.run

        def fake_run(target, goal, folder, command, progress):
            progress("disassemble: Thing.exe")
            return "Summary line.\nMore.\n```json\n" + json.dumps(BLUEPRINT) + "\n```"
        rea.run = fake_run
        try:
            answer = job.start("C:/Apps/Thing", "how it updates")
            done.wait(5)
        finally:
            rea.run = original
        self.assertIn("in the background", answer)
        self.assertEqual(told, [("Reverse engineering Thing", "outputs/2026 RE.md", True)])
        self.assertEqual(filed[0][0], "RE Thing")
        self.assertIn("Full report: outputs/2026 RE.md", filed[0][1])
        self.assertEqual(job.running, [])
        self.assertNotIn("```json", saved[0][1])  # the blueprint is for the screen, not the written report
        self.assertEqual([event for event, _ in events], ["rea_job", "rea_step", "rea_job"])
        finished = events[-1][1]["job"]
        self.assertEqual((finished["status"], finished["counts"]), ("done", {"parts": 2}))
        self.assertEqual(job.jobs.get(finished["id"])["blueprint"]["links"][0]["label"], "IPC")
        self.assertEqual(job.jobs.recent("rea")[0]["title"], "Thing")

    def test_missing_pieces_are_said_before_anything_starts(self) -> None:
        job = rea.ReverseEngineering(save=None, library=None, done=None, workspace=Path("."), command=lambda: "claude",
                                     node=lambda: None)
        self.assertIn("Node.js 22.23", job.start("x"))
        job.command = lambda: None
        self.assertIn("Claude Code isn't installed", job.problem())

    def test_the_tool_asks_first_and_is_off_by_default(self) -> None:
        self.assertIn("off", execute_tool("reverse_engineer", {"target": "x"}, None, lambda *_: True))
        started: list = []
        declined = execute_tool("reverse_engineer", {"target": "C:/Apps/Thing"}, None, lambda *_: False,
                                reverse=lambda target, goal, engine: started.append(target))
        self.assertIn("declined", declined)
        self.assertEqual(started, [])


class RaeTests(unittest.TestCase):
    """RAE, Rea's second engine: a website's API captured in its own headless browser and turned into a client."""

    def client(self, folder: Path) -> Path:
        script = folder / "api_client.py"
        script.write_text("import requests\nBASE = 'https://shop.example.com/api'\n"
                          "def items():\n    return requests.get('https://shop.example.com/api/items').json()\n",
                          encoding="utf-8")
        return script

    def test_steps_come_from_the_json_stream(self) -> None:
        self.assertEqual(rea.rae_progress_line({"event": "tool_start", "name": "mcp__playwright__browser_navigate",
                                                "input": {"url": "https://shop.example.com"}}),
                         "navigate: https://shop.example.com")
        self.assertEqual(rea.rae_progress_line({"event": "progress", "message": "analysis_started"}), "analysis started")
        self.assertEqual(rea.rae_progress_line({"event": "tool_end", "name": "x"}), "")

    def test_it_runs_headless_on_the_plan_and_reads_the_result(self) -> None:
        folder = Path(tempfile.mkdtemp())
        script = self.client(folder)
        stream = "\n".join(json.dumps(event) for event in (
            {"event": "tool_start", "name": "browser_click", "input": {"element": "Load more"}},
            {"event": "result", "schema_version": 1, "status": "ok", "run_id": "r1", "script_path": str(script),
             "har_path": None, "mode": "chrome-mcp", "usage": {"total_cost_usd": 0.42}}))
        calls, steps = [], []

        def runner(arguments, **options):
            calls.append((arguments, options))
            return subprocess.CompletedProcess(arguments, 0, stream, "")
        import os
        os.environ["ANTHROPIC_API_KEY"] = "sk-test"
        self.addCleanup(os.environ.pop, "ANTHROPIC_API_KEY", None)
        answer = rea.run_rae("https://shop.example.com", "the catalogue", folder, "reverse-api-engineer", runner, steps.append)
        arguments, options = calls[0]
        self.assertIn("--headless", arguments)  # its own browser, never the owner's signed-in Chrome
        self.assertEqual(arguments[arguments.index("--url") + 1], "https://shop.example.com")
        self.assertEqual(arguments[arguments.index("--output-dir") + 1], str(folder))
        self.assertNotIn("ANTHROPIC_API_KEY", options["env"])  # on the owner's plan, like REA
        self.assertEqual(answer["run_id"], "r1")
        report = rea.rae_report("https://shop.example.com", "the catalogue", answer)
        self.assertIn("- https://shop.example.com/api/items", report)
        self.assertIn("def items():", report)
        self.assertIn("about $0.42", report)
        plan = rea.rae_blueprint(answer, report)
        self.assertEqual([part["id"] for part in plan["parts"]], ["site", "api", "client"])  # no HAR in this mode
        self.assertIn("https://shop.example.com/api/items", plan["parts"][1]["findings"])

    def test_a_failed_run_says_why(self) -> None:
        failed = json.dumps({"event": "result", "status": "error", "error": "login wall", "script_path": None})
        with self.assertRaisesRegex(RuntimeError, "login wall"):
            rea.run_rae("https://x.example.com", "", Path(tempfile.mkdtemp()), "rae",
                        lambda arguments, **options: subprocess.CompletedProcess(arguments, 1, failed, ""))

    def test_only_web_addresses_and_missing_pieces_are_said_first(self) -> None:
        job = rea.ReverseEngineering(save=None, library=None, done=None, workspace=Path("."), command=lambda: "claude",
                                     node=lambda: (24, 22, 1), rae=lambda: None)
        self.assertIn("needs a web address", job.start("C:/Apps/Thing", engine="rae"))
        self.assertIn("uv tool install reverse-api-engineer==", job.start("https://shop.example.com", engine="rae"))
        job.rae, job.node = (lambda: "reverse-api-engineer"), (lambda: (16, 0, 0))
        self.assertIn("Node.js 18", job.problem("rae"))
        self.assertTrue(rea.is_web_address("https://shop.example.com/x"))
        self.assertFalse(rea.is_web_address("shop"))

    def test_a_job_files_the_client_in_outputs_and_the_library(self) -> None:
        saved, filed, told, events = [], [], [], []
        done = threading.Event()
        workspace = Path(tempfile.mkdtemp())
        job = rea.ReverseEngineering(save=lambda title, text: saved.append(text) or Path("outputs/2026 RAE.md"),
                                     library=lambda title, note: filed.append((title, note)),
                                     done=lambda title, result, ok: told.append(ok), workspace=workspace,
                                     command=lambda: None, node=lambda: (24, 22, 1), rae=lambda: "reverse-api-engineer",
                                     notify=lambda event, data: events.append(data) or (
                                         event == "rea_job" and data["job"]["status"] != "running" and done.set()))
        script = self.client(workspace)
        original = rea.run_rae

        def fake(url, goal, folder, command, progress):
            progress("navigate: " + url)
            return {"status": "ok", "run_id": "r2", "script_path": str(script), "har_path": str(workspace / "x.har")}
        rea.run_rae = fake
        try:
            answer = job.start("https://shop.example.com", "", engine="rae")
            done.wait(5)
        finally:
            rea.run_rae = original
        self.assertIn("RAE", answer)
        self.assertEqual(told, [True])
        self.assertIn("def items():", saved[0])
        finished = events[-1]["job"]
        self.assertEqual((finished["engine"], finished["counts"]), ("rae", {"parts": 4}))  # site, HAR, API, client

    def test_reas_form_picks_the_engine(self) -> None:
        import sys
        import types
        try:
            import tkinter  # noqa: F401
        except ImportError:
            sys.modules["tkinter"] = types.SimpleNamespace(Tk=object, TclError=Exception)
        import dashboard
        started: list = []
        reverse = types.SimpleNamespace(problem=lambda engine: "", start=lambda *args: started.append(args))
        app = types.SimpleNamespace(settings={"reverse_on": True}, reverse=reverse)
        start = dashboard.AlfredApp._act_rea_start
        self.assertIn("web address", start(app, {"target": "C:/Apps/Thing", "engine": "rae"})["error"])
        self.assertIsNone(start(app, {"target": "https://shop.example.com", "goal": "items", "engine": "rae"}))
        self.assertIsNone(start(app, {"target": "C:/Apps/Thing"}))
        self.assertEqual(started, [("https://shop.example.com", "items", "rae"), ("C:/Apps/Thing", "", "rea")])

    def test_the_tool_passes_the_engine(self) -> None:
        started: list = []
        execute_tool("reverse_engineer", {"target": "https://shop.example.com", "engine": "rae"}, None, lambda *_: True,
                     reverse=lambda target, goal, engine: started.append(engine) or "Started.")
        self.assertEqual(started, ["rae"])


if __name__ == "__main__":
    unittest.main()

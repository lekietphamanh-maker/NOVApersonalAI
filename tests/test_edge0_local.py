"""Edge0 on this PC: the OpenAI chat format in and out of Ollama's shape, busy and down fall back to Ollama."""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from unittest.mock import patch

import agent as agent_module
import edge0_local
import roommasters
from agent import Agent
from edge0_local import Edge0, Edge0Busy, Settings
from memory import Memory


class FakeEdge0(BaseHTTPRequestHandler):
    """edge0-infer serve: one alias, SSE chat with a tool call, or 429 while busy."""
    busy = False
    bodies: list[dict[str, Any]] = []

    def log_message(self, *_args: Any) -> None:
        pass

    def _json(self, code: int, data: dict[str, Any]) -> None:
        payload = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        self._json(200, {"object": "list", "data": [{"id": "edge0_35b", "object": "model"}]})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeEdge0.bodies.append(body)
        if FakeEdge0.busy:
            self._json(429, {"error": {"message": "busy", "type": "rate_limit", "param": None, "code": "busy"}})
            return
        if body["model"] != "edge0_35b":
            self._json(404, {"error": {"code": "model_not_found"}})
            return
        if not body["stream"]:
            self._json(200, {"choices": [{"message": {"role": "assistant", "content": "Plain answer."}, "finish_reason": "stop"}]})
            return
        chunks = [{"choices": [{"delta": {"reasoning_content": "thinking..."}}]},
                  {"choices": [{"delta": {"content": "Let me "}}]},
                  {"choices": [{"delta": {"content": "check."}}]},
                  {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "get_weather", "arguments": '{"pla'}}]}}]},
                  {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'ce": "Hanoi"}'}}]}, "finish_reason": "tool_calls"}]}]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for chunk in chunks:
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeEdge0)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def setUp(self) -> None:
        FakeEdge0.busy, FakeEdge0.bodies = False, []
        self.engine = Edge0(Settings(on=True, port=self.server.server_address[1]))

    def test_streamed_answer_comes_back_in_ollama_shape(self) -> None:
        spoken: list[str] = []
        tools = [{"type": "function", "function": {"name": "get_weather", "parameters": {"type": "object"}}}]
        reply = self.engine.chat([{"role": "user", "content": "weather?"}], tools, think=False, on_text=spoken.append)
        self.assertEqual(spoken, ["Let me ", "check."])  # the reasoning is never spoken
        self.assertEqual(reply["message"]["content"], "Let me check.")
        self.assertEqual(reply["message"]["tool_calls"], [{"id": "c1", "function": {"name": "get_weather", "arguments": {"place": "Hanoi"}}}])
        sent = FakeEdge0.bodies[-1]
        self.assertEqual((sent["model"], sent["reasoning_effort"], sent["tools"]), ("edge0_35b", "none", tools))
        self.assertNotIn("options", sent)  # Ollama's fields would be refused with 400

    def test_whole_answer_without_a_listener(self) -> None:
        reply = self.engine.chat([{"role": "user", "content": "hi"}], [], think=True, on_text=None)
        self.assertEqual(reply, {"message": {"role": "assistant", "content": "Plain answer."}})
        self.assertEqual(FakeEdge0.bodies[-1]["reasoning_effort"], "medium")

    def test_busy_and_down_raise_for_the_fallback(self) -> None:
        FakeEdge0.busy = True
        with self.assertRaisesRegex(Edge0Busy, "busy"):
            self.engine.chat([{"role": "user", "content": "hi"}], [], False, None)
        down = Edge0(Settings(on=True, port=1))
        with self.assertRaisesRegex(Edge0Busy, "isn't running"):
            down.chat([{"role": "user", "content": "hi"}], [], False, None)

    def test_a_second_request_waits_then_gives_way(self) -> None:
        self.engine._turn.acquire()
        try:
            with patch.object(edge0_local, "WAIT_FOR_TURN", 0.05), self.assertRaisesRegex(Edge0Busy, "another request"):
                self.engine.chat([{"role": "user", "content": "hi"}], [], False, None)
        finally:
            self.engine._turn.release()


class FormatTests(unittest.TestCase):
    def test_tool_results_get_their_calls_ids(self) -> None:
        history = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
                   {"role": "assistant", "content": "", "tool_calls": [
                       {"function": {"name": "a", "arguments": {"x": 1}}}, {"function": {"name": "b", "arguments": {}}}]},
                   {"role": "tool", "tool_name": "a", "content": "A"}, {"role": "tool", "tool_name": "b", "content": "B"}]
        out = edge0_local.openai_messages(history)
        calls = out[2]["tool_calls"]
        self.assertEqual(calls[0]["function"], {"name": "a", "arguments": '{"x": 1}'})
        self.assertEqual([out[3]["tool_call_id"], out[4]["tool_call_id"]], [calls[0]["id"], calls[1]["id"]])
        self.assertNotIn("tool_name", out[3])

    def test_settings_are_checked(self) -> None:
        self.assertEqual(Settings.from_saved({"device": "rocm", "port": 5}).as_dict()["device"], "cpu")
        self.assertEqual(Settings.from_saved({"port": 5}).port, edge0_local.DEFAULT_PORT)
        self.assertEqual(Settings(exe="", on=True).problem(), "")  # no path: Nova uses a server already running
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder, "edge0-infer.exe")
            exe.write_bytes(b"")
            self.assertIn("model.json", Settings(exe=str(exe), model_dir=folder).problem())
            Path(folder, "model.json").write_text("{}")
            self.assertEqual(Settings(exe=str(exe), model_dir=folder).problem(), "")
        self.assertIn("isn't at", Settings(exe="/nope/edge0-infer.exe").problem())

    def test_start_runs_serve_on_loopback_with_the_model(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder, "edge0-infer.exe")
            exe.write_bytes(b"")
            Path(folder, "model.json").write_text("{}")
            engine = Edge0(Settings(on=True, exe=str(exe), model_dir=folder, device="vulkan", port=8123))
            launched: list[list[str]] = []

            class Process:
                def poll(self) -> None:
                    return None

            answers = iter([False, False, True])
            with patch.object(Edge0, "ready", lambda self, timeout=2.0: next(answers)):
                engine.start(popen=lambda args, **_kw: launched.append(args) or Process(), sleep=lambda _s: None)
            self.assertEqual(launched, [[str(exe), "serve", "--model", folder, "--device", "vulkan", "--port", "8123"]])


class Stub:
    """Edge0 as the agent sees it."""
    def __init__(self, answer: dict[str, Any] | None = None, fail: str = "", speak_first: str = "") -> None:
        self.answer, self.fail, self.speak_first, self.alias, self.calls = answer, fail, speak_first, "edge0_35b", 0

    def chat(self, messages: Any, tools: Any, think: bool, on_text: Any) -> dict[str, Any]:
        self.calls += 1
        if self.speak_first and on_text is not None:
            on_text(self.speak_first)
        if self.fail:
            raise Edge0Busy(self.fail)
        return self.answer


class AgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.agent = Agent(memory=Memory(Path(self.folder.name) / "m.db"))

    def tearDown(self) -> None:
        self.folder.cleanup()

    def test_edge0_answers_local_calls(self) -> None:
        self.agent.edge0 = Stub({"message": {"role": "assistant", "content": "From Edge0."}})
        with patch.object(agent_module, "_http_json", side_effect=AssertionError("Ollama must not be called")):
            reply = self.agent._chat_once([{"role": "user", "content": "hi"}], [])
        self.assertEqual(reply["message"]["content"], "From Edge0.")
        self.assertEqual(self.agent._local_name(), edge0_local.LABEL)

    def test_busy_edge0_falls_back_to_ollama(self) -> None:
        self.agent.edge0 = Stub(fail="Edge0 answered 429 (busy)")
        with patch.object(agent_module, "_http_json", return_value={"message": {"role": "assistant", "content": "From Ollama."}}) as ollama:
            reply = self.agent._chat_once([{"role": "user", "content": "hi"}], [])
        self.assertEqual(reply["message"]["content"], "From Ollama.")
        self.assertEqual(ollama.call_args[0][0], f"{self.agent.base_url}/api/chat")
        self.assertIn("busy", self.agent.turn_stats["edge0_skipped"])

    def test_failure_after_speaking_is_not_said_twice(self) -> None:
        self.agent.edge0 = Stub(fail="stopped", speak_first="Hello ")
        with patch.object(agent_module, "_stream_chat", side_effect=AssertionError("no second answer")):
            with self.assertRaises(agent_module.OllamaError):
                self.agent._chat_once([{"role": "user", "content": "hi"}], [], on_text=lambda _piece: None)

    def test_ollama_cloud_and_a_roommasters_own_model_skip_edge0(self) -> None:
        stub = Stub({"message": {"role": "assistant", "content": "x"}})
        self.agent.edge0 = stub
        with patch.object(agent_module, "_http_json", return_value={"message": {"role": "assistant", "content": "cloud"}}):
            self.agent._chat_once([{"role": "user", "content": "hi"}], [], model="gpt-oss:120b-cloud")
        self.assertEqual(stub.calls, 0)
        self.agent.room_brains["forge"] = roommasters.RoomBrain(mode="local", model="qwen2.5-coder:7b")
        with self.agent._as_roommaster("forge"):
            self.assertIsNone(self.agent.edge0)
            self.assertEqual(self.agent.model, "qwen2.5-coder:7b")
        self.assertIs(self.agent.edge0, stub)  # Nova's own turns get Edge0 back


if __name__ == "__main__":
    unittest.main()


class DashboardTests(unittest.TestCase):
    def app(self, saved: dict[str, Any]) -> Any:
        import sys
        import types
        try:
            import tkinter  # noqa: F401
        except ImportError:
            sys.modules["tkinter"] = types.SimpleNamespace(Tk=object, TclError=Exception)
        import dashboard
        updates: list[dict[str, Any]] = []
        app = types.SimpleNamespace(settings=saved, agent=types.SimpleNamespace(edge0=None), updates=updates,
                                    _update=lambda **changes: updates.append(changes))
        app._save_setting = lambda key, value: saved.__setitem__(key, value)
        for method in ("_act_edge0", "_apply_edge0"):
            setattr(app, method, types.MethodType(getattr(dashboard.AlfredApp, method), app))
        return app

    def test_turning_it_on_uses_a_running_server_and_off_clears_it(self) -> None:
        app = self.app({})
        with patch.object(Edge0, "ready", lambda self, timeout=2.0: False):
            self.assertIsNone(app._act_edge0({"on": True, "device": "vulkan"}))
            self.assertIsInstance(app.agent.edge0, Edge0)
            self.assertEqual(app.settings["edge0"]["device"], "vulkan")
            for _ in range(50):
                if "not running" in app.updates[-1]["edge0"]["status"]:
                    break
                threading.Event().wait(0.02)
        self.assertIn("not running", app.updates[-1]["edge0"]["status"])
        app._act_edge0({"on": False})
        self.assertIsNone(app.agent.edge0)
        self.assertEqual(app.updates[-1]["edge0"]["status"], "off")

    def test_a_wrong_path_is_refused_before_saving(self) -> None:
        app = self.app({})
        answer = app._act_edge0({"on": True, "exe": "/nope/edge0-infer.exe"})
        self.assertEqual(answer["ok"], False)
        self.assertNotIn("edge0", app.settings)

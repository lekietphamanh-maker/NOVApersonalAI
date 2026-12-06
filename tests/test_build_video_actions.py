"""The build-video tools wired into the app: which vision brain reads it, the board getting the model + anatomy, and
a project saved from the owner's answers. No network, no real model (the vision ask is a stub)."""
from __future__ import annotations

import json
import unittest
from unittest import mock

import build_video
import build_video_actions


def make_app(vision_model="qwen2.5vl:7b", privacy="secrets", claude=False):
    class App(build_video_actions.BuildVideoActions):
        pass
    app = App()
    app.state = {"model": {"vision": vision_model}}
    app.agent = type("Agent", (), {"base_url": "http://127.0.0.1:11434"})()
    app._private_topics = lambda: privacy
    app._api_entries = lambda: []
    app._api_entry = lambda: None
    app._api_key = lambda entry: ""
    app._last_build = None
    app.emitted: list = []
    app.ui = type("Ui", (), {"emit": lambda _self, event: app.emitted.append(event)})()
    app.saved: list = []
    app._library = lambda: type("Shelf", (), {"save": lambda _self, title, **kw: app.saved.append((title, kw))
                                              or type("Project", (), {"title": title})()})()
    return app


class VisionChoiceTests(unittest.TestCase):
    def test_local_model_first_then_claude_then_none_when_personal(self) -> None:
        self.assertEqual(make_app()._build_vision()[1], "the vision model on this PC")
        with mock.patch.object(build_video_actions.claude_expert, "available", lambda: True):
            self.assertIn("Claude", make_app(vision_model="")._build_vision()[1])
            self.assertIsNone(make_app(vision_model="", privacy="personal")._build_vision())
        self.assertIsNone(make_app(vision_model="")._build_vision())  # nothing set up at all


class AnalyzeTests(unittest.TestCase):
    MEDIA = build_video.VideoMedia("https://youtu.be/abc", "Desktop CNC", "rails", "Bob", 60, ["cnc"], ["ZnJhbWU="])

    def test_analyze_puts_model_and_anatomy_on_the_board_and_offers_a_project(self) -> None:
        app = make_app()
        with mock.patch.object(build_video, "fetch_media", return_value=self.MEDIA), \
             mock.patch.object(build_video_actions, "_ask_ollama_vision", return_value=AnalysisReply.REPLY):
            answer = app._build_video_tool("analyze_build_video", {"url": "watch this https://youtu.be/abc"}, lambda *_: True)
        add_build = next(event for event in app.emitted if event["command"] == "add_build")
        self.assertEqual(add_build["title"], "Desktop CNC")
        self.assertEqual(len(json.loads(add_build["spec"])["parts"]), 3)
        self.assertIn("gantry rail", add_build["anatomy"])
        self.assertIsNotNone(app._last_build)
        self.assertIn("start_build_project", answer)
        self.assertIn("(1)", answer)  # the scoping questions are listed for the brain to ask

    def test_no_link_and_no_vision_are_explained(self) -> None:
        self.assertIn("give the video link", make_app()._analyze_build_video("no link here"))
        self.assertIn("can't read videos yet", make_app(vision_model="")._analyze_build_video("https://youtu.be/abc"))

    def test_a_fetch_failure_is_a_plain_message_not_a_crash(self) -> None:
        app = make_app()
        with mock.patch.object(build_video, "fetch_media", side_effect=build_video.VideoFetchError("private, sign-in needed")):
            answer = app._analyze_build_video("https://instagram.com/reel/x")
        self.assertIn("sign-in", answer)
        self.assertEqual(app.emitted, [])


class StartProjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = make_app()
        self.app._last_build = build_video.parse_analysis(AnalysisReply.REPLY, "https://youtu.be/abc")

    def test_declined_saves_nothing(self) -> None:
        answer = self.app._build_video_tool("start_build_project", {"title": "Desktop CNC"}, lambda *_: False)
        self.assertIn("declined", answer)
        self.assertEqual(self.app.saved, [])

    def test_saves_an_idea_from_the_answers(self) -> None:
        answer = self.app._start_build_project(
            {"title": "Desktop CNC", "purpose": "engrave PCBs", "budget": "$400", "approach": "source parts"},
            lambda *_: True)
        self.assertEqual(len(self.app.saved), 1)
        title, fields = self.app.saved[0]
        self.assertEqual(title, "Desktop CNC")
        self.assertEqual(fields["status"], "idea")
        self.assertIn("engrave PCBs", fields["note"])
        self.assertEqual(fields["next"], "source parts")
        self.assertIn("Saved", answer)
        self.assertTrue(any(event["type"] == "library_changed" for event in self.app.emitted))

    def test_without_an_analysis_it_asks_to_analyze_first(self) -> None:
        self.app._last_build = None
        self.assertIn("analyze the build video first", self.app._start_build_project({}, lambda *_: True))


class AnalysisReply:
    REPLY = json.dumps({
        "is_build": True, "title": "Desktop CNC", "summary": "A small 3-axis CNC on aluminium rails.",
        "parts": [
            {"name": "base frame", "shape": "plate", "qty": 1, "size": [6, 0.3, 6], "pos": [0, 0, 0]},
            {"name": "gantry rail", "shape": "rod", "qty": 2, "size": [6, 0.2, 0.2], "pos": [0, 2, 0]},
            {"name": "spindle", "shape": "cylinder", "size": [0.6, 1.5, 0.6], "pos": [0, 2.5, 0]}],
        "tools_needed": ["allen keys"], "skills": ["wiring"]})


if __name__ == "__main__":
    unittest.main()

"""Instant commands: the everyday requests done without any AI, and everything else still going to the model."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import instant_commands as quick
from agent import Agent
from memory import Memory


class MatchTests(unittest.TestCase):
    def test_timers(self) -> None:
        cases = {"Set a timer for 5 minutes": {"minutes": 5, "seconds": 0},
                 "nova, 10 minute timer for tea": {"minutes": 10, "seconds": 0, "label": "tea"},
                 "timer for 3 min": {"minutes": 3, "seconds": 0}, "start a 90 second timer": {"minutes": 1, "seconds": 30},
                 "set a timer for two hours": {"minutes": 120, "seconds": 0},
                 "set timer for half an hour": {"minutes": 30, "seconds": 0}}
        for said, arguments in cases.items():
            self.assertEqual(quick.match(said), quick.Instant("set_timer", arguments), said)
        self.assertEqual(quick.match("cancel the timer").tool, "cancel_timer")
        self.assertIsNone(quick.match("set a timer for 900 hours"))

    def test_max_mode_on_and_off(self) -> None:
        for said in ("turn off max mode", "turn max mode off", "exit max mode", "max mode off",
                     "close the max mode", "turn off advanced mode"):
            self.assertEqual(quick.match(said), quick.Instant("advance", {"on": False}), said)
        for said in ("turn on max mode", "max mode", "enter max mode", "advance mode on"):
            self.assertEqual(quick.match(said), quick.Instant("advance", {"on": True}), said)
        self.assertEqual(quick.match("open max").tool, quick.match("open the max room").tool)
        self.assertNotEqual(quick.match("open max").tool, "advance")

    def test_sound_music_time_and_apps(self) -> None:
        self.assertEqual(quick.match("turn it down a lot").arguments, {"action": "volume_down", "times": 10})
        self.assertEqual(quick.match("louder please").arguments["action"], "volume_up")
        self.assertEqual(quick.match("next song").arguments["action"], "next")
        self.assertEqual(quick.match("pause").arguments["action"], "play_pause")
        self.assertEqual(quick.match("What time is it?").tool, "time")
        self.assertEqual(quick.match("open Spotify"), quick.Instant("open", {"app": "spotify"}))
        self.assertEqual(quick.spoken_time(datetime(2026, 11, 20, 9, 5)), "It's 09:05.")

    def test_anything_more_goes_to_the_ai(self) -> None:
        for said in ("set a timer for 5 minutes and remind me to call mom", "what's the weather", "play some jazz",
                     "open the pod bay doors", "why is the sky blue", "pause the video when the ad starts"):
            self.assertIsNone(quick.match(said), said)


class AgentTests(unittest.TestCase):
    def test_done_without_any_model(self) -> None:
        agent = Agent(model="test", memory=Memory(Path(tempfile.mkdtemp()) / "m.sqlite3"))
        started: list = []
        agent.timers = type("Timers", (), {"start": lambda self, seconds, label: started.append((seconds, label)) or
                                           "Timer set: 5 minutes."})()
        agent._chat = lambda *_a, **_k: self.fail("no model should be asked")
        self.assertEqual(agent.ask("set a timer for 5 minutes", lambda *_: True), "Timer set: 5 minutes.")
        self.assertEqual(started, [(300, "")])
        self.assertEqual(agent.memory.recent_messages(limit=2)[-1]["brain"], "instant")
        self.assertIn("without AI", __import__("agent").describe_timing(agent.turn_stats))
        with patch("media_keys.press") as press:
            self.assertEqual(agent.ask("next song", lambda *_: True), "Next one.")
        press.assert_called_once_with("next", 1)


class RoomCommandTests(unittest.TestCase):
    """Summoning a room's agent by name, with or without a verb, and with the 'Hey Nova' lead stripped."""

    def _id(self, text: str) -> str | None:
        import instant_commands
        quick = instant_commands.match(text)
        return quick.arguments["id"] if quick and quick.tool == "open_room" else None

    def _satellite(self, text: str) -> tuple[str, str] | None:
        import instant_commands
        quick = instant_commands.match(text)
        return (quick.arguments["id"], quick.arguments.get("satellite", "")) if quick and quick.tool == "open_room" else None

    def test_agent_and_satellite_open_that_function(self) -> None:
        self.assertEqual(self._satellite("Geo, globe"), ("world", "globe"))
        self.assertEqual(self._satellite("hey geo open the route"), ("world", "route"))
        self.assertEqual(self._satellite("Geo, God's Eye"), ("world", "godseye"))
        self.assertEqual(self._satellite("Memo show me the library"), ("brain", "library"))
        self.assertEqual(self._satellite("Iris holo"), ("vision", "camera"))
        self.assertEqual(self._satellite("Iris screen"), ("vision", "screen"))
        self.assertEqual(self._satellite("Faba network"), ("forge", "network"))
        self.assertEqual(self._satellite("Max sentry"), ("max", "sentry"))

    def test_unknown_satellite_is_not_an_instant_command(self) -> None:
        self.assertIsNone(self._satellite("Geo, what's the tallest mountain"))
        self.assertIsNone(self._satellite("Memo globe"))  # the globe is Geo's

    def test_bare_name_opens_the_room(self) -> None:
        self.assertEqual(self._id("Memo"), "brain")
        self.assertEqual(self._id("Geo"), "world")

    def test_verb_and_room_word(self) -> None:
        self.assertEqual(self._id("open the brain room"), "brain")
        self.assertEqual(self._id("go to Iris"), "vision")
        self.assertEqual(self._id("hey nova, Faba"), "forge")

    def test_not_a_room(self) -> None:
        self.assertIsNone(self._id("what's the weather"))
        self.assertIsNone(self._id("open notepad"))

    def test_turn_off_camera_by_voice(self) -> None:
        import instant_commands
        for phrase in ("turn off the camera", "close camera", "stop creative mode", "exit the webcam"):
            quick = instant_commands.match(phrase)
            self.assertIsNotNone(quick, phrase)
            self.assertEqual(quick.tool, "close_creative", phrase)


if __name__ == "__main__":
    unittest.main()

"""Waking a room agent by name: "Hey Memo" / "Hey Geo" wake like "Hey Nova" and name which room to open. This tests the
detection on synthetic recognizer words (no audio or model), the same way the Nova wake was first checked."""
from __future__ import annotations

import unittest

import voice


def heard(*words: str, conf: float = 0.9) -> list[dict]:
    return [{"word": word, "conf": conf, "start": index * 0.3, "end": index * 0.3 + 0.3}
            for index, word in enumerate(words)]


class AgentWakeTests(unittest.TestCase):
    def test_hey_nova_still_wakes_and_names_nova(self) -> None:
        words = heard("hey", "nova")
        self.assertIsNotNone(voice.wake_end(words))
        self.assertEqual(voice.woke_name(words), "nova")
        self.assertIsNone(voice.AGENT_ROOMS.get("nova"))  # Nova is not a room

    def test_hey_memo_wakes_and_opens_the_brain_room(self) -> None:
        words = heard("hey", "memo")
        self.assertIsNotNone(voice.wake_end(words))
        self.assertEqual(voice.woke_name(words), "memo")
        self.assertEqual(voice.AGENT_ROOMS["memo"], "brain")

    def test_each_agent_name_maps_to_a_room(self) -> None:
        for name, room in voice.AGENT_ROOMS.items():
            self.assertEqual(voice.woke_name(heard("hey", name)), name)
            self.assertIn(room, {"today", "brain", "world", "vision", "forge", "max"})

    def test_no_name_no_wake(self) -> None:
        self.assertIsNone(voice.wake_end(heard("hey", "there")))
        self.assertEqual(voice.woke_name(heard("what", "time")), "")

    def test_low_confidence_does_not_wake(self) -> None:
        self.assertIsNone(voice.wake_end(heard("hey", "memo", conf=0.2)))


if __name__ == "__main__":
    unittest.main()

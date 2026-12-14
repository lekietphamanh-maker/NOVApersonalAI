"""Failure notes: a short line when a turn went wrong (corrected, asked again, or Nova couldn't), never the
conversation, never from a private turn."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import failure_notes
from agent import Agent


class ReasonTests(unittest.TestCase):
    def test_a_correction_blames_the_request_before_it(self) -> None:
        self.assertEqual([("weather in hanoi", "the owner said it was wrong")],
                         failure_notes.reasons("weather in hanoi", "No, I said Celsius", "Sorry, 31 C."))

    def test_asking_the_same_thing_again_counts(self) -> None:
        self.assertEqual([("Play my music!", "the owner had to ask again")],
                         failure_notes.reasons("Play my music!", "play my music", "Playing."))

    def test_nova_saying_she_couldnt_counts_and_a_fine_turn_doesnt(self) -> None:
        self.assertEqual([("open obs", "Nova said she couldn't do it")],
                         failure_notes.reasons("", "open obs", "I couldn't find OBS on this PC."))
        self.assertEqual([], failure_notes.reasons("hi", "what time is it", "It's 3 pm."))

    def test_notes_are_short_redacted_and_capped(self) -> None:
        folder = Path(tempfile.mkdtemp())
        failure_notes.note(folder, "x " * 200, "the owner had to ask again")
        failure_notes.note(folder, "use key sk-ant-api03-" + "a" * 40 + " please", "Nova said she couldn't do it")
        notes = failure_notes.read(folder)
        self.assertEqual(failure_notes.REQUEST_CHARS, len(notes[0]["request"]))
        self.assertNotIn("a" * 40, notes[1]["request"])


class AgentHookTests(unittest.TestCase):
    def make(self) -> tuple[Agent, Path]:
        agent, folder = Agent.__new__(Agent), Path(tempfile.mkdtemp())
        agent.failure_notes_folder, agent._previous_request, agent._private = folder, "", False
        return agent, folder

    def test_a_correction_after_a_turn_is_noted(self) -> None:
        agent, folder = self.make()
        agent._note_failures("weather in hanoi", "It's 88 F.")
        agent._note_failures("that's wrong, celsius please", "31 C.")
        self.assertEqual(["weather in hanoi"], [note["request"] for note in failure_notes.read(folder)])

    def test_private_turns_and_an_unset_folder_note_nothing(self) -> None:
        agent, folder = self.make()
        agent._private = True
        agent._note_failures("read my mail", "I couldn't sign in.")
        agent.failure_notes_folder = None
        agent._private = False
        agent._note_failures("open obs", "I couldn't find OBS.")
        self.assertEqual([], failure_notes.read(folder))


if __name__ == "__main__":
    unittest.main()

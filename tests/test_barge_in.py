"""Cutting Nova off by voice, not just by name. A hold word ("stop", "wait"...) said over her holds her at once;
a hold word on its own is not treated as a request. These test the pure word logic on synthetic recognizer words
(no audio or model), the same way the wake detection is checked."""
from __future__ import annotations

import unittest

import voice


def heard(*words: str, conf: float = 0.9) -> list[dict]:
    return [{"word": word, "conf": conf, "start": index * 0.3, "end": index * 0.3 + 0.3}
            for index, word in enumerate(words)]


class WantsToInterruptTests(unittest.TestCase):
    def test_every_hold_word_cuts_her_off(self) -> None:
        for word in voice.INTERRUPT_WORDS:
            self.assertEqual(voice.wants_to_interrupt(heard(word)), word)

    def test_a_hold_word_mid_sentence_counts(self) -> None:
        self.assertEqual(voice.wants_to_interrupt(heard("no", "wait", "nova")), "wait")

    def test_ordinary_words_do_not_cut_her_off(self) -> None:
        self.assertIsNone(voice.wants_to_interrupt(heard("hey", "nova")))
        self.assertIsNone(voice.wants_to_interrupt(heard("what", "time", "is", "it")))
        self.assertIsNone(voice.wants_to_interrupt([]))

    def test_her_own_faint_echo_is_too_unsure_to_cut_her_off(self) -> None:
        # The barge-in recognizer must be 80% sure: her residual echo saying "stop" comes back low-confidence.
        self.assertIsNone(voice.wants_to_interrupt(heard("stop", conf=0.4)))

    def test_hold_word_is_in_the_barge_grammar_but_not_the_wake_grammar(self) -> None:
        import json
        barge, wake = json.loads(voice.BARGE_GRAMMAR), json.loads(voice.WAKE_GRAMMAR)
        self.assertIn("stop", barge)
        self.assertNotIn("stop", wake)
        self.assertIn("hey nova", barge)  # the name still cuts her off too


class OnlyInterruptionTests(unittest.TestCase):
    def test_a_lone_hold_word_is_not_a_request(self) -> None:
        self.assertTrue(voice.only_interruption("stop"))
        self.assertTrue(voice.only_interruption("wait, stop"))
        self.assertTrue(voice.only_interruption("Hold on"))

    def test_a_hold_word_with_a_request_after_it_is_a_request(self) -> None:
        self.assertFalse(voice.only_interruption("stop, open notepad"))
        self.assertFalse(voice.only_interruption("wait what is the time"))

    def test_plain_speech_is_a_request(self) -> None:
        self.assertFalse(voice.only_interruption("open notepad"))
        self.assertFalse(voice.only_interruption(""))


if __name__ == "__main__":
    unittest.main()

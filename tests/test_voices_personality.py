"""Roommasters sound like themselves: each has its own way of talking and its own speed and pitch, and nobody (Nova
included) pads replies with AI filler; a filler sentence that slips through is dropped from the reply and not spoken."""
from __future__ import annotations

import struct
import unittest

import piper_voice
import roommasters
from plain_text import AI_VOCABULARY, ANTI_SLOP_RULE, BANNED_PHRASES, plain_reply, without_slop
from rooms import ROOMS


class PersonalityTests(unittest.TestCase):
    def test_every_roommaster_has_its_own_way_of_talking_and_delivery(self) -> None:
        styles = {room.speech for room in ROOMS.values()}
        self.assertEqual(len(styles), len(ROOMS), "no two Roommasters talk the same way")
        self.assertEqual(set(roommasters.DELIVERY), set(ROOMS))
        self.assertEqual(len(set(roommasters.DELIVERY.values())), len(ROOMS))
        for room_id, room in ROOMS.items():
            self.assertIn("Habit:", room.speech)
            self.assertIn("Catchphrase", room.speech)
            persona = roommasters.persona(room_id)
            self.assertIn(room.speech, persona)
            self.assertIn(ANTI_SLOP_RULE, persona)
            speed, pitch = roommasters.DELIVERY[room_id]
            self.assertTrue(0.85 <= speed <= 1.2 and 0.9 <= pitch <= 1.1, room_id)

    def test_the_ban_also_steers_away_from_machine_sounding_words(self) -> None:
        for word in ("delve", "tapestry", "testament", "pivotal"):
            self.assertIn(word, AI_VOCABULARY)
            self.assertIn(f'"{word}"', ANTI_SLOP_RULE)
        self.assertIn("one dash", ANTI_SLOP_RULE)

    def test_nova_has_the_same_ban(self) -> None:
        import agent
        for prompt in (agent.SYSTEM_PROMPT, agent.CLAUDE_SYSTEM, agent.FREE_CLOUD_SYSTEM):
            self.assertIn(ANTI_SLOP_RULE, prompt)
        for phrase in ("Great question", "I'd be happy to", "Certainly", "Let me know if"):
            self.assertIn(phrase, BANNED_PHRASES)


class FillerTests(unittest.TestCase):
    def test_filler_sentences_and_leads_are_dropped(self) -> None:
        self.assertEqual(without_slop("Great question! The train leaves at 6."), "The train leaves at 6.")
        self.assertEqual(without_slop("Certainly, the train leaves at 6. Let me know if you need anything else."),
                         "The train leaves at 6.")
        self.assertEqual(without_slop("I'd be happy to help with that. It's 5 km."), "It's 5 km.")
        reply = plain_reply("Sure thing! It's 5 km. 😀 I hope this helps!")
        self.assertTrue(reply.startswith("It's 5 km.") and "hope" not in reply and "😀" not in reply, reply)

    def test_real_words_that_look_like_filler_stay(self) -> None:
        for text in ("Absolutely nothing changed.", "The course of action is clear.", "Of course not everyone agrees, "
                     "but most do."):
            self.assertEqual(without_slop(text), text)

    def test_a_reply_that_is_only_filler_stays_on_screen_but_is_not_spoken(self) -> None:
        self.assertEqual(without_slop("Of course!"), "Of course!")
        self.assertEqual(piper_voice.speakable("Of course!").strip(), "")
        self.assertEqual(piper_voice.speakable("Great question! It's 5 km.").strip(), "It's 5 km.")


class DeliveryTests(unittest.TestCase):
    def test_pitch_shift_raises_the_voice_and_shortens_it_to_match(self) -> None:
        pcm = struct.pack("<1000h", *([1000, -1000] * 500))
        self.assertEqual(piper_voice.pitch_shift(pcm, 1.0), pcm)
        self.assertAlmostEqual(len(piper_voice.pitch_shift(pcm, 1.25)) / len(pcm), 0.8, places=2)
        self.assertAlmostEqual(len(piper_voice.pitch_shift(pcm, 0.8)) / len(pcm), 1.25, places=2)

    def test_the_voice_is_made_at_speed_over_pitch_then_shifted(self) -> None:
        calls = []
        original = piper_voice._synthesize
        piper_voice._synthesize = lambda voice, text, speed: calls.append(speed) or (b"\x00\x00" * 2400, 24000)
        try:
            pcm, rate = piper_voice.synthesize("Onyx (US, male, deep)", "Noted.", speed=0.93, pitch=0.93)
        finally:
            piper_voice._synthesize = original
        self.assertAlmostEqual(calls[0], 1.0)  # 0.93 / 0.93: the pitch drop alone slows it to 0.93
        self.assertEqual(rate, 24000)
        self.assertGreater(len(pcm), 2400 * 2)

    def test_a_roommasters_line_carries_its_delivery(self) -> None:
        from voice import SpokenLine
        line = SpokenLine.of("Noted.", "Onyx (US, male, deep)", "", roommasters.DELIVERY["max"])
        self.assertEqual(line.delivery, (0.93, 0.93))
        self.assertEqual(SpokenLine.of("Hi.", None, "").delivery, (1.0, 1.0))


if __name__ == "__main__":
    unittest.main()

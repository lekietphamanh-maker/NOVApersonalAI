"""The VoiceStudio neural-TTS client: it POSTs the text and turns the reply into PCM16 + sample rate, parses a WAV,
keeps whole samples, and returns None on any failure so Nova falls back to its built-in voice."""
from __future__ import annotations

import struct
import unittest

import neural_voice


def wav(pcm: bytes, rate: int = 22050) -> bytes:
    header = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    header += b"data" + struct.pack("<I", len(pcm))
    return header + pcm


class NeuralVoiceTests(unittest.TestCase):
    def test_parses_a_wav_reply(self) -> None:
        pcm = b"\x01\x02\x03\x04\x05\x06"
        result = neural_voice.synthesize("iris", "hello", fetch=lambda url, body, timeout: wav(pcm, 16000))
        self.assertEqual(result, (pcm, 16000))

    def test_raw_pcm_reply_uses_the_default_rate_and_even_length(self) -> None:
        pcm, rate = neural_voice.synthesize("memo", "hi", fetch=lambda url, body, timeout: b"\x01\x02\x03\x04\x05")
        self.assertEqual(rate, neural_voice.DEFAULT_SAMPLE_RATE)
        self.assertEqual(len(pcm), 4)  # the dangling half sample is dropped

    def test_a_network_failure_returns_none(self) -> None:
        def boom(url, body, timeout):
            raise OSError("not running")
        self.assertIsNone(neural_voice.synthesize("geo", "hi", fetch=boom))

    def test_empty_text_is_none(self) -> None:
        self.assertIsNone(neural_voice.synthesize("geo", "   ", fetch=lambda *a: b"x"))

    def test_the_request_names_the_voice_and_text(self) -> None:
        seen = {}
        def capture(url, body, timeout):
            seen["url"], seen["body"] = url, body
            return wav(b"\x00\x00")
        neural_voice.synthesize("faba", "build it", "http://127.0.0.1:9000", fetch=capture)
        self.assertTrue(seen["url"].endswith("/v1/audio/speech"))
        self.assertIn(b"faba", seen["body"])
        self.assertIn(b"build it", seen["body"])


if __name__ == "__main__":
    unittest.main()

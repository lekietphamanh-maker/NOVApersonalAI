"""Silero VAD (S9): it finds the speech in a real recording, trims Whisper's audio to it, keeps Whisper off silence, and
only real speech holds a request open. The recording is espeak-ng saying "Hey Nova, open my calendar for tomorrow
morning." with a second of silence on each side (speech from 1.0 s to 4.5 s)."""
from __future__ import annotations

import json
import queue
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy

import speech_activity
import voice

RATE = speech_activity.SAMPLE_RATE
CLIP = Path(__file__).parent / "fixtures" / "speech_with_silence.wav"


def recording() -> bytes:
    with wave.open(str(CLIP)) as clip:
        return clip.readframes(clip.getnframes())


def silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(seconds * RATE)


def hiss(seconds: float) -> bytes:
    return numpy.random.default_rng(7).normal(0, 2500, int(seconds * RATE)).astype(numpy.int16).tobytes()


@unittest.skipUnless(speech_activity.available(), "sherpa-onnx is not installed")
class DetectorTests(unittest.TestCase):
    def test_the_speech_is_found_where_it_is(self) -> None:
        spans = speech_activity.speech_spans(recording())
        self.assertEqual(len(spans), 1)
        start, end = (sample / RATE for sample in spans[0])
        self.assertAlmostEqual(start, 1.0, delta=0.3)
        self.assertAlmostEqual(end, 4.5, delta=0.4)

    def test_trimmed_to_the_speech_with_a_little_room(self) -> None:
        audio = recording()
        trimmed = speech_activity.trim_to_speech(audio)
        self.assertLess(len(trimmed), len(audio) - RATE * 2)  # most of the 2 s of silence is gone
        self.assertGreater(len(trimmed), int(3.0 * RATE) * 2)  # the 3.5 s of speech is not cut into
        self.assertIn(trimmed, audio)

    def test_silence_and_hiss_are_not_speech(self) -> None:
        self.assertEqual(speech_activity.trim_to_speech(silence(3)), b"")
        self.assertEqual(speech_activity.trim_to_speech(hiss(3)), b"")

    def test_streaming_hears_the_speech_and_not_the_quiet(self) -> None:
        watch, audio, step = speech_activity.SpeechWatch(), recording(), RATE // 4 * 2  # 0.25 s chunks
        heard = [watch.hears_speech(audio[start:start + step]) for start in range(0, len(audio), step)]
        self.assertFalse(any(heard[:3]))  # the first 0.75 s is silence
        self.assertTrue(any(heard[5:16]))  # 1.25 s to 4 s is speech


class Whisper:
    def __init__(self) -> None:
        self.heard: list[bytes] = []

    def transcribe(self, pcm16: bytes) -> str:
        self.heard.append(pcm16)
        return "whisper heard it"


def controller_with(whisper: Whisper) -> voice.VoiceController:
    controller = voice.VoiceController.__new__(voice.VoiceController)
    controller.whisper = whisper
    controller._notify = lambda _text: None
    return controller


@unittest.skipUnless(speech_activity.available(), "sherpa-onnx is not installed")
class WhisperGateTests(unittest.TestCase):
    def test_whisper_hears_only_the_speech(self) -> None:
        whisper = Whisper()
        text = controller_with(whisper)._better_transcript("hey nova open calendar", [recording()])
        self.assertEqual(text, "whisper heard it")
        self.assertLess(len(whisper.heard[0]), len(recording()))

    def test_speech_vosk_missed_still_goes_to_whisper(self) -> None:
        whisper = Whisper()  # an accent Vosk couldn't parse: Vosk heard nothing, Whisper gets its turn
        self.assertEqual(controller_with(whisper)._better_transcript("", [recording()]), "whisper heard it")

    def test_whisper_never_hears_silence_even_when_vosk_guessed_a_word(self) -> None:
        whisper = Whisper()
        self.assertEqual(controller_with(whisper)._better_transcript("the", [silence(2)]), "the")
        self.assertEqual(whisper.heard, [])


class WithoutTheDetectorTests(unittest.TestCase):
    def test_vosk_hearing_a_word_stays_the_gate(self) -> None:
        whisper = Whisper()
        with patch.object(speech_activity, "available", return_value=False):
            self.assertEqual(controller_with(whisper)._better_transcript("", [silence(1)]), "")
            self.assertEqual(controller_with(whisper)._better_transcript("hi", [silence(1)]), "whisper heard it")
        self.assertEqual(whisper.heard, [silence(1)])  # untrimmed, as before


@unittest.skipUnless(speech_activity.available(), "sherpa-onnx is not installed")
class PauseTests(unittest.TestCase):
    def test_vosk_guessing_words_out_of_quiet_no_longer_holds_the_request_open(self) -> None:
        class Recognizer:  # Vosk's partial guess on every chunk of silence, never a final result
            def AcceptWaveform(self, _chunk: bytes) -> bool:  # noqa: N802 - Vosk's name
                time.sleep(0.01)
                return False

            def PartialResult(self) -> str:  # noqa: N802
                return json.dumps({"partial": "the"})

        audio: queue.Queue[tuple[bytes, float | None]] = queue.Queue()
        for _ in range(3000):  # 30 s of chunks at the recognizer's pace: far past the 12 s cap if the guesses counted
            audio.put((silence(0.032), None))
        controller = voice.VoiceController.__new__(voice.VoiceController)
        controller.whisper_settings = {"pause_seconds": 0.8}
        controller._stop = threading.Event()
        started = time.monotonic()
        self.assertEqual(controller._rest_of_request(Recognizer(), audio, []), "")
        self.assertLess(time.monotonic() - started, 3)


if __name__ == "__main__":
    unittest.main()

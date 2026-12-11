"""Silero VAD: which parts of the mic audio are someone speaking (S9).

The model is Silero VAD (MIT, github.com/snakers4/silero-vad; licenses/silero-vad-MIT.txt), run through sherpa-onnx,
which Nova already ships for the Kokoro voice, so nothing new is installed. The 0.6 MB model sits in assets/.

Two uses in voice.py:
- Whisper gate: Whisper runs only on a recording with speech in it, trimmed to that speech. On silence or a cough
  Whisper invents words ("Thank you."). Before, the gate was Vosk hearing a word, which shut Whisper out of exactly
  the accented speech Vosk can't parse.
- End of a request: the pause timer restarts on real speech, not on Vosk guessing a word out of fan noise.
Without sherpa-onnx or the model file, available() is False and voice.py works as it did before.
"""
from __future__ import annotations

import importlib.util
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2
MODEL_FILE = "silero_vad.onnx"
THRESHOLD = 0.5
MIN_SPEECH_SECONDS = 0.25  # shorter bursts (a click, a cough) aren't speech
MIN_SILENCE_SECONDS = 0.3  # a gap between words shorter than this doesn't end the speech
PAD_SECONDS = 0.2  # kept on both sides of the speech, so Whisper hears the first and last sounds whole
WINDOW_SAMPLES = 512  # Silero's frame at 16 kHz
BUFFER_SECONDS = 30  # finished stretches are taken out as they come, so this only holds the one in progress


def model_path() -> Path:
    base = Path(getattr(sys, "_MEIPASS", None) or Path(__file__).parent)  # PyInstaller: see voice.default_model_path
    return base / "assets" / MODEL_FILE


@lru_cache(maxsize=1)
def available() -> bool:
    return importlib.util.find_spec("sherpa_onnx") is not None and model_path().is_file()


def new_detector() -> Any:
    """A fresh Silero detector. Each stream needs its own: it remembers the audio it was given."""
    import sherpa_onnx

    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = str(model_path())
    config.silero_vad.threshold = THRESHOLD
    config.silero_vad.min_speech_duration = MIN_SPEECH_SECONDS
    config.silero_vad.min_silence_duration = MIN_SILENCE_SECONDS
    config.sample_rate = SAMPLE_RATE
    return sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=BUFFER_SECONDS)


def _floats(pcm16: bytes) -> Any:
    import numpy

    usable = len(pcm16) - len(pcm16) % BYTES_PER_SAMPLE
    return numpy.frombuffer(pcm16[:usable], dtype=numpy.int16).astype(numpy.float32) / 32768.0


def speech_spans(pcm16: bytes) -> list[tuple[int, int]]:
    """(first sample, end sample) of each stretch of speech in a 16 kHz mono recording."""
    # Fed a frame at a time with finished stretches taken out as they come: handed a whole recording at once, the
    # detector kept only its last stretch.
    detector, samples, spans = new_detector(), _floats(pcm16), []

    def take_finished() -> None:
        while not detector.empty():
            segment = detector.front
            spans.append((segment.start, segment.start + len(segment.samples)))
            detector.pop()
    for start in range(0, len(samples), WINDOW_SAMPLES):
        detector.accept_waveform(samples[start:start + WINDOW_SAMPLES])
        take_finished()
    detector.flush()
    take_finished()
    return spans


def trim_to_speech(pcm16: bytes) -> bytes:
    """The recording from just before the first speech to just after the last, or b"" when nobody spoke."""
    spans = speech_spans(pcm16)
    if not spans:
        return b""
    pad = int(PAD_SECONDS * SAMPLE_RATE)
    start = max(0, spans[0][0] - pad) * BYTES_PER_SAMPLE
    end = min(len(pcm16) // BYTES_PER_SAMPLE, spans[-1][1] + pad) * BYTES_PER_SAMPLE
    return pcm16[start:end]


class SpeechWatch:
    """Streaming: feed mic chunks as they arrive and learn whether someone is talking right now."""

    def __init__(self) -> None:
        self._detector = new_detector()

    def hears_speech(self, chunk: bytes) -> bool:
        self._detector.accept_waveform(_floats(chunk))
        talking = bool(self._detector.is_speech_detected())
        while not self._detector.empty():  # finished stretches aren't needed: keep the buffer small
            self._detector.pop()
        return talking

"""Whisper bench (S9): words misheard are counted right, the faster engine stays unless it mishears clearly more,
model loading isn't timed, and the saved verdict names the winner."""
from __future__ import annotations

import json
import tempfile
import unittest
import wave
from pathlib import Path

import voice_bench


def result(engine: str, wer: float, seconds: float) -> voice_bench.EngineResult:
    return voice_bench.EngineResult(engine, wer, (seconds,) * 10, 30.0)


class WordErrorTests(unittest.TestCase):
    def test_substitutions_drops_and_additions(self) -> None:
        self.assertEqual(voice_bench.word_error_rate("Hey Nova, open my calendar.", "hey nova open my calendar"), 0.0)
        self.assertEqual(voice_bench.word_error_rate("call Keith now", "call keys now"), 1 / 3)
        self.assertEqual(voice_bench.word_error_rate("call Keith now", "call now"), 1 / 3)
        self.assertEqual(voice_bench.word_error_rate("call Keith now", "please call Keith now"), 1 / 3)
        self.assertEqual(voice_bench.word_error_rate("I'll be there", "I will be there"), 2 / 3)


class VerdictTests(unittest.TestCase):
    def test_the_faster_engine_stays(self) -> None:
        winner, line = voice_bench.verdict([result("whisper.cpp", 0.06, 1.2), result("faster-whisper", 0.07, 0.6)])
        self.assertEqual((winner.engine, line), ("faster-whisper", "KEEP faster-whisper (fastest)"))

    def test_not_when_it_mishears_clearly_more(self) -> None:
        winner, line = voice_bench.verdict([result("whisper.cpp", 0.05, 1.2), result("faster-whisper", 0.09, 0.6)])
        self.assertEqual(winner.engine, "whisper.cpp")
        self.assertIn("misheard over 2% more words", line)


class RunTests(unittest.TestCase):
    def test_same_clips_for_both_warm_up_untimed_verdict_saved(self) -> None:
        data = Path(tempfile.mkdtemp())
        folder = voice_bench.clip_folder(data)
        folder.mkdir()
        lines = {"clip01.wav": "open my calendar", "clip02.wav": "call Keith"}
        for name in lines:
            with wave.open(str(folder / name), "wb") as clip:
                clip.setnchannels(1)
                clip.setsampwidth(2)
                clip.setframerate(16_000)
                clip.writeframes(b"\x00\x00" * 16_000)
        (folder / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
        heard: dict[str, list[bytes]] = {"whisper.cpp": [], "faster-whisper": []}

        def engine(name: str, replies: list[str]):
            answers = iter(replies)

            def make():
                def transcribe(pcm16: bytes) -> str:
                    heard[name].append(pcm16)
                    return next(answers)
                return transcribe
            return make
        original = dict(voice_bench.ENGINES)
        voice_bench.ENGINES.update({
            "whisper.cpp": engine("whisper.cpp", ["warm", "open my calendar", "call keith"]),
            "faster-whisper": engine("faster-whisper", ["warm", "open my calendar", "call keys"])})
        try:
            self.assertEqual(voice_bench.run(data, ["whisper.cpp", "faster-whisper"]), 0)
        finally:
            voice_bench.ENGINES.clear()
            voice_bench.ENGINES.update(original)
        self.assertEqual(len(heard["whisper.cpp"]), 3)  # a warm-up plus both clips
        self.assertEqual(heard["whisper.cpp"], heard["faster-whisper"])
        saved = json.loads((data / voice_bench.VERDICT_FILE).read_text(encoding="utf-8"))
        self.assertIn(saved["winner"], {"whisper.cpp", "faster-whisper"})
        by_engine = {item["engine"]: item for item in saved["results"]}
        self.assertEqual(by_engine["whisper.cpp"]["wer"], 0.0)
        self.assertAlmostEqual(by_engine["faster-whisper"]["wer"], 1 / 5)

    def test_one_engine_missing_means_no_verdict(self) -> None:
        data = Path(tempfile.mkdtemp())
        folder = voice_bench.clip_folder(data)
        folder.mkdir()
        (folder / "lines.json").write_text("{}", encoding="utf-8")

        def missing():
            raise RuntimeError("not installed")
        original = dict(voice_bench.ENGINES)
        voice_bench.ENGINES.update({"whisper.cpp": missing, "faster-whisper": missing})
        try:
            self.assertEqual(voice_bench.run(data, list(original)), 1)
        finally:
            voice_bench.ENGINES.clear()
            voice_bench.ENGINES.update(original)
        self.assertFalse((data / voice_bench.VERDICT_FILE).exists())


if __name__ == "__main__":
    unittest.main()

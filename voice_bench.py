"""Whisper bench (S9): Nova's whisper.cpp against faster-whisper (OpenJarvis's speech engine), on the owner's own voice.

    python voice_bench.py record          read 10 lines aloud; the clips stay in the data folder, nothing is sent
    python voice_bench.py run             both engines transcribe the same clips; prints and saves the verdict

Each engine gets the same clips, model size (small.en), greedy decoding and vocabulary prompt. Its first clip is a
warm-up and not timed, so loading the model doesn't count. Scored on word error rate (WER) and seconds per clip.
The verdict: the faster engine stays, unless it mishears more than WER_SLACK more words than the other.

faster-whisper isn't part of Nova: `pip install faster-whisper` first (MIT; it downloads its small.en model, ~480 MB,
from Hugging Face on the first run). On the RX 6600 XT both run on the CPU: CTranslate2 has no AMD GPU support on
Windows, and whisper.cpp v1.9.2 ships no Vulkan build for it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import whisper_engine

SAMPLE_RATE = 16_000
BENCH_FOLDER = "voice_bench"
VERDICT_FILE = "voice_bench.json"
WER_SLACK = 0.02  # two words in a hundred
LINES = (
    "Hey Nova, open my calendar for tomorrow morning.",
    "What's the weather in Wilmington today?",
    "Add a task to finish my CHM 151 lab report.",
    "Explain thermochemistry like I'm new to it.",
    "Turn on building mode and show me the breadboard.",
    "Search the web for the latest AMD graphics driver.",
    "Remind me in twenty minutes to call Keith.",
    "Draft a reply saying I'll be there at three.",
    "What did I read about microeconomics last week?",
    "Play some music and turn the volume down a little.",
)

Transcriber = Callable[[bytes], str]


def words(text: str) -> list[str]:
    return re.sub(r"[^\w\s']", " ", text.lower()).split()


def word_error_rate(reference: str, heard: str) -> float:
    """Words substituted, dropped or added, per word said (edit distance over words)."""
    said, got = words(reference), words(heard)
    previous = list(range(len(got) + 1))
    for index, word in enumerate(said, 1):
        current = [index]
        for position, other in enumerate(got, 1):
            current.append(min(previous[position] + 1, current[-1] + 1, previous[position - 1] + (word != other)))
        previous = current
    return previous[-1] / max(1, len(said))


@dataclass(frozen=True)
class EngineResult:
    engine: str
    wer: float
    seconds: tuple[float, ...]
    audio_seconds: float

    @property
    def median(self) -> float:
        return statistics.median(self.seconds) if self.seconds else 0.0

    @property
    def real_time_factor(self) -> float:
        return sum(self.seconds) / self.audio_seconds if self.audio_seconds else 0.0

    def line(self) -> str:
        return (f"{self.engine}: {self.wer:.1%} words misheard; {self.median:.2f} s per clip "
                f"({self.real_time_factor:.2f}x real time)")


def bench(engine: str, transcribe: Transcriber, clips: list[tuple[bytes, str]]) -> EngineResult:
    transcribe(clips[0][0])  # warm-up: loading the model isn't what's measured
    errors = said = 0.0
    seconds, audio_seconds = [], 0.0
    for pcm16, reference in clips:
        started = time.perf_counter()
        heard = transcribe(pcm16)
        seconds.append(round(time.perf_counter() - started, 3))
        audio_seconds += len(pcm16) / 2 / SAMPLE_RATE
        errors += word_error_rate(reference, heard) * len(words(reference))
        said += len(words(reference))
    return EngineResult(engine, errors / max(1, said), tuple(seconds), audio_seconds)


def verdict(results: list[EngineResult]) -> tuple[EngineResult, str]:
    """The faster engine, unless it mishears more than WER_SLACK more words than the most accurate one."""
    most_accurate = min(results, key=lambda result: result.wer)
    good_enough = [result for result in results if result.wer <= most_accurate.wer + WER_SLACK]
    winner = min(good_enough, key=lambda result: result.median)
    reason = ("fastest" if winner is min(results, key=lambda result: result.median)
              else f"the faster one misheard over {WER_SLACK:.0%} more words")
    return winner, f"KEEP {winner.engine} ({reason})"


# ---------- engines ----------

def whisper_cpp() -> Transcriber:
    if not whisper_engine.installed_any():
        raise RuntimeError("Whisper (whisper.cpp) isn't installed: Settings → Voice → Whisper → Install.")
    return whisper_engine.WhisperEngine(whisper_engine.DEFAULT_MODEL).transcribe


def faster_whisper() -> Transcriber:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("faster-whisper isn't installed: python -m pip install faster-whisper") from exc
    import numpy

    model = WhisperModel(whisper_engine.DEFAULT_MODEL, device="cpu", compute_type="int8",
                         cpu_threads=max(2, min(8, (os.cpu_count() or 4) - 2)))  # the same threads whisper.cpp gets
    prompt = whisper_engine.build_prompt(whisper_engine.DEFAULT_VOCABULARY)

    def transcribe(pcm16: bytes) -> str:
        audio = numpy.frombuffer(pcm16, dtype=numpy.int16).astype(numpy.float32) / 32768.0
        segments, _info = model.transcribe(audio, language="en", beam_size=1, temperature=0.0, initial_prompt=prompt)
        return " ".join(segment.text.strip() for segment in segments)
    return transcribe


ENGINES: dict[str, Callable[[], Transcriber]] = {"whisper.cpp": whisper_cpp, "faster-whisper": faster_whisper}


# ---------- clips ----------

def clip_folder(data: Path) -> Path:
    return data / BENCH_FOLDER


def load_clips(data: Path) -> list[tuple[bytes, str]]:
    folder = clip_folder(data)
    references = json.loads((folder / "lines.json").read_text(encoding="utf-8"))
    clips = []
    for name, reference in references.items():
        with wave.open(str(folder / name)) as clip:
            clips.append((clip.readframes(clip.getnframes()), reference))
    return clips


def record(data: Path) -> None:
    import sounddevice

    folder = clip_folder(data)
    folder.mkdir(parents=True, exist_ok=True)
    references = {}
    for number, line in enumerate(LINES, 1):
        input(f"\n{number}/{len(LINES)}  Press Enter, then say:\n    {line}\n  and press Enter again when done.")
        chunks: list[bytes] = []
        with sounddevice.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                                        callback=lambda data_in, *_: chunks.append(bytes(data_in))):
            input("  recording...")
        name = f"clip{number:02d}.wav"
        with wave.open(str(folder / name), "wb") as clip:
            clip.setnchannels(1)
            clip.setsampwidth(2)
            clip.setframerate(SAMPLE_RATE)
            clip.writeframes(b"".join(chunks))
        references[name] = line
    (folder / "lines.json").write_text(json.dumps(references, indent=2), encoding="utf-8")
    print(f"\nSaved {len(LINES)} clips in {folder}. Next: python voice_bench.py run")


def run(data: Path, engine_names: list[str]) -> int:
    clips = load_clips(data)
    results = []
    for name in engine_names:
        try:
            results.append(bench(name, ENGINES[name](), clips))
        except RuntimeError as exc:
            print(f"{name}: skipped ({exc})")
            continue
        print(results[-1].line())
    if len(results) < 2:
        print("Need both engines for a verdict.")
        return 1
    winner, line = verdict(results)
    print(line)
    (data / VERDICT_FILE).write_text(json.dumps({"winner": winner.engine, "results": [asdict(result) for result in results]},
                                                indent=2), encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Bench whisper.cpp against faster-whisper on your own voice.")
    parser.add_argument("action", choices=("record", "run"))
    parser.add_argument("--engines", default=",".join(ENGINES), help="comma separated: " + ", ".join(ENGINES))
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args()
    data = args.data_dir or whisper_engine.folder().parent  # Nova's data folder
    if args.action == "record":
        record(data)
        return 0
    return run(data, [name.strip() for name in args.engines.split(",") if name.strip() in ENGINES])


if __name__ == "__main__":
    sys.exit(main())

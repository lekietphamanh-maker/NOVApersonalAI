"""Neural TTS through VoiceStudio's local API — a per-agent voice, run as an external app so its AGPL code never enters
Nova. Nova only POSTs text and plays the audio that comes back. Every failure returns None so the caller falls straight
back to the current Piper/SAPI voice: with neural voice off, or VoiceStudio not running, Nova speaks exactly as before.

VoiceStudio exposes an OpenAI-compatible endpoint (POST <base>/v1/audio/speech). The exact voice names come from its
Model Manager on the owner's PC; set them in config (per-agent voice ids). This module is intentionally forgiving about
the response: raw PCM16 or a WAV both work.
"""
from __future__ import annotations

import json
import struct
from typing import Callable
from urllib.request import Request, urlopen

DEFAULT_URL = "http://127.0.0.1:3900"  # where Nova's Separate apps catalog runs VoiceStudio
DEFAULT_MODEL = "voicestudio"
DEFAULT_SAMPLE_RATE = 24000
USER_AGENT = "Nova-NeuralVoice/1.0"


def _post(url: str, body: bytes, timeout: float) -> bytes:
    request = Request(url, data=body, method="POST",
                      headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def _pcm_from_wav(data: bytes) -> tuple[bytes, int] | None:
    """If the reply is a WAV, return its PCM16 samples and sample rate; None if it isn't a WAV we understand."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    offset = 12
    sample_rate = DEFAULT_SAMPLE_RATE
    while offset + 8 <= len(data):
        chunk_id = data[offset:offset + 4]
        size = struct.unpack_from("<I", data, offset + 4)[0]
        payload = data[offset + 8:offset + 8 + size]
        if chunk_id == b"fmt " and len(payload) >= 16:
            sample_rate = struct.unpack_from("<I", payload, 4)[0]
        elif chunk_id == b"data":
            return payload, sample_rate
        offset += 8 + size + (size & 1)
    return None


def synthesize(voice: str, text: str, base_url: str = DEFAULT_URL, model: str = DEFAULT_MODEL,
               timeout: float = 20.0, fetch: Callable[[str, bytes, float], bytes] = _post) -> tuple[bytes, int] | None:
    """Ask VoiceStudio to speak `text` in `voice`; return (PCM16 bytes, sample rate) or None on any problem."""
    if not text.strip():
        return None
    body = json.dumps({"model": model, "voice": voice or "default", "input": text,
                       "response_format": "wav"}).encode("utf-8")
    try:
        data = fetch(f"{base_url.rstrip('/')}/v1/audio/speech", body, timeout)
    except Exception:
        return None  # not running, blocked, timed out — the caller falls back to the built-in voice
    if not data:
        return None
    wav = _pcm_from_wav(data)
    pcm, rate = wav if wav is not None else (data, DEFAULT_SAMPLE_RATE)  # a WAV, else already raw PCM16
    pcm = pcm[: len(pcm) - (len(pcm) % 2)]  # whole 16-bit samples only, so playback never trips on a half sample
    return (pcm, rate) if pcm else None


def healthy(base_url: str = DEFAULT_URL, timeout: float = 3.0,
            fetch: Callable[[str, float], bytes] | None = None) -> bool:
    """Is VoiceStudio answering? Used to show its status in Settings; never blocks speaking."""
    def _get(url: str, t: float) -> bytes:
        with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=t) as response:
            return response.read(64)
    getter = fetch or _get
    try:
        getter(f"{base_url.rstrip('/')}/v1/models", timeout)
        return True
    except Exception:
        return False

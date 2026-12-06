"""Captures what the PC is playing out of its speakers (a movie, a video, music, a game) so the echo filter can
take ALL of it out of the microphone, not just Nova's own voice. Without this, sound from the speaker reaches the
mic and Nova can mishear a line from a film as "Hey Nova" or as a command.

Nova already removes her own voice because she knows exactly what she played. The same trick works for everything
else once we have a copy of it: on Windows, WASAPI loopback hands us the mix going to the speaker, and we feed that
to the same EchoSuppressor as the reference. The mic chunk is then cleaned against it.

The captured audio is only ever used as a throwaway cancellation reference inside the echo filter, frame by frame.
It is never written to disk, never kept, and never sent anywhere.

Loopback is a Windows feature here; on other systems (no supported loopback device) the tap is a no-op and Nova
runs exactly as before, just without cancelling non-Nova speaker sound.
"""
from __future__ import annotations

import threading
from typing import Callable

import numpy

# The echo filter resamples to its own rate, so any device rate is fine; we just downmix to one channel for it.
BLOCK_SECONDS = 0.05  # 50 ms blocks: small enough that the reference tracks the mic, big enough to stay cheap


def downmix_to_int16(block: numpy.ndarray) -> bytes:
    """A loopback block (float32, mono or multi-channel, -1..1) -> mono int16 PCM bytes for the echo filter."""
    data = numpy.asarray(block, dtype=numpy.float32)
    if data.ndim == 2:
        data = data.mean(axis=1)  # average the channels: the speaker mix is what the mic hears
    scaled = numpy.clip(data * 32768.0, -32768.0, 32767.0)
    return scaled.astype(numpy.int16).tobytes()


class SpeakerTap:
    """Streams the speaker mix to `feed(pcm16, sample_rate, started_at)` while running. Start it with wake listening,
    stop it when listening stops. Failing to open (unsupported platform, no loopback device) leaves `active` False
    and records why in `reason`; Nova keeps working without it."""

    def __init__(self, feed: Callable[[bytes, int, float], None]) -> None:
        self._feed = feed
        self._lock = threading.Lock()
        self._stream = None
        self.active = False
        self.reason = ""

    def start(self) -> bool:
        with self._lock:
            if self.active:
                return True
            try:
                import time

                import sounddevice as sd
                loopback = self._wasapi_loopback(sd)
                if loopback is None:
                    self.reason = "System-audio loopback needs Windows (WASAPI); speaker sound is not being cancelled."
                    return False
                device_index, settings = loopback
                info = sd.query_devices(device_index)
                channels = max(1, int(info.get("max_input_channels") or info.get("max_output_channels") or 2))
                samplerate = int(info.get("default_samplerate") or 48_000)
                blocksize = max(1, int(samplerate * BLOCK_SECONDS))

                def callback(indata, frames, time_info, status):  # noqa: ANN001 - sounddevice signature
                    try:
                        started_at = time.monotonic() - frames / samplerate
                        self._feed(downmix_to_int16(indata), samplerate, started_at)
                    except Exception:  # noqa: BLE001 - a bad block must never crash the audio thread
                        pass
                self._stream = sd.InputStream(
                    device=device_index, channels=channels, samplerate=samplerate, blocksize=blocksize,
                    dtype="float32", callback=callback, extra_settings=settings,
                )
                self._stream.start()
                self.active = True
                self.reason = ""
                return True
            except Exception as exc:  # noqa: BLE001 - any failure: run on without the tap
                self.reason = f"Couldn't tap system audio to cancel speaker sound: {exc}"
                self._close_locked()
                return False

    def stop(self) -> None:
        with self._lock:
            self._close_locked()
            self.active = False

    def _close_locked(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:  # noqa: BLE001 - already gone; nothing to keep
                pass
            self._stream = None

    @staticmethod
    def _wasapi_loopback(sd):
        """The default output device opened for loopback, as (device_index, extra_settings); None if unsupported.
        WASAPI loopback (python-sounddevice >= 0.5) records the mix sent to an output device as if it were an input."""
        try:
            settings = sd.WasapiSettings(loopback=True)
        except (AttributeError, TypeError):
            return None  # not Windows, or a sounddevice too old for the loopback flag
        try:
            device_index = sd.default.device[1]  # the current default output
            if device_index is None or device_index < 0:
                return None
        except Exception:  # noqa: BLE001 - no default output to tap
            return None
        return device_index, settings

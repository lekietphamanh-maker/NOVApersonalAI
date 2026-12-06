"""The speaker tap: downmix of the loopback block, and a graceful no-op when loopback isn't available (so Nova
runs on without cancelling speaker sound rather than crashing)."""
from __future__ import annotations

import unittest

import numpy

import speaker_tap


class DownmixTests(unittest.TestCase):
    def test_stereo_is_averaged_to_mono_int16(self) -> None:
        block = numpy.array([[1.0, -1.0], [0.5, 0.5], [0.0, 0.0]], dtype=numpy.float32)
        pcm = speaker_tap.downmix_to_int16(block)
        samples = numpy.frombuffer(pcm, dtype=numpy.int16)
        self.assertEqual(len(samples), 3)
        self.assertEqual(samples[0], 0)            # +1 and -1 average to silence
        self.assertEqual(samples[1], 16384)        # 0.5 * 32768
        self.assertEqual(samples[2], 0)

    def test_mono_block_passes_through(self) -> None:
        block = numpy.array([0.25, -0.25], dtype=numpy.float32)
        samples = numpy.frombuffer(speaker_tap.downmix_to_int16(block), dtype=numpy.int16)
        self.assertEqual(list(samples), [8192, -8192])

    def test_loud_samples_are_clipped_not_wrapped(self) -> None:
        block = numpy.array([2.0, -2.0], dtype=numpy.float32)  # past full scale
        samples = numpy.frombuffer(speaker_tap.downmix_to_int16(block), dtype=numpy.int16)
        self.assertEqual(list(samples), [32767, -32768])

    def test_empty_block_is_empty_bytes(self) -> None:
        self.assertEqual(speaker_tap.downmix_to_int16(numpy.zeros(0, dtype=numpy.float32)), b"")


class TapLifecycleTests(unittest.TestCase):
    def test_start_fails_gracefully_without_loopback(self) -> None:
        # No sounddevice / no WASAPI loopback in this environment: start() must not raise, must stay inactive,
        # must say why, and must never have fed anything.
        fed: list[tuple] = []
        tap = speaker_tap.SpeakerTap(lambda pcm, rate, at: fed.append((pcm, rate, at)))
        self.assertFalse(tap.start())
        self.assertFalse(tap.active)
        self.assertTrue(tap.reason)
        self.assertEqual(fed, [])
        tap.stop()  # safe to stop one that never started
        self.assertFalse(tap.active)


if __name__ == "__main__":
    unittest.main()

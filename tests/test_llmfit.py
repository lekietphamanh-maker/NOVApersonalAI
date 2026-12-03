"""The optional llmfit second opinion: a line of model names when llmfit answers, None whenever it is missing, errors,
times out, or gives nothing usable — so Nova always falls back to its own picker."""
from __future__ import annotations

import subprocess
import unittest

import llmfit


class Done:
    def __init__(self, code: int, out: str = "") -> None:
        self.returncode, self.stdout, self.stderr = code, out, ""


class LlmfitTests(unittest.TestCase):
    def test_recommend_reads_the_json(self) -> None:
        out = '{"recommendations": [{"model": "qwen3:8b"}, {"name": "llama3.1:8b"}, {"id": "phi3"}]}'
        line = llmfit.recommend(limit=2, runner=lambda *a, **k: Done(0, out))
        self.assertEqual(line, "llmfit (second opinion): qwen3:8b, llama3.1:8b")

    def test_a_plain_list_also_works(self) -> None:
        line = llmfit.recommend(runner=lambda *a, **k: Done(0, '["qwen3:8b", "gemma2"]'))
        self.assertIn("qwen3:8b", line)

    def test_missing_binary_is_none(self) -> None:
        def missing(*a, **k):
            raise FileNotFoundError("no llmfit")
        self.assertIsNone(llmfit.recommend(runner=missing))
        self.assertFalse(llmfit.available(runner=missing))

    def test_bad_output_is_none(self) -> None:
        self.assertIsNone(llmfit.recommend(runner=lambda *a, **k: Done(0, "not json")))
        self.assertIsNone(llmfit.recommend(runner=lambda *a, **k: Done(1, "err")))

    def test_available_true_on_zero_exit(self) -> None:
        self.assertTrue(llmfit.available(runner=lambda *a, **k: Done(0, "llmfit 1.1.19")))


if __name__ == "__main__":
    unittest.main()

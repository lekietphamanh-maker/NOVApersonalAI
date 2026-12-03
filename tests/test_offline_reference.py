"""The offline reference answers law and defensive-topic questions from the folded hacker-laws and BlueTeam-Tools, and
says so plainly when nothing matches."""
from __future__ import annotations

import unittest

import offline_reference
import token_budget


class OfflineReferenceTests(unittest.TestCase):
    def test_a_named_law_comes_back(self) -> None:
        answer = offline_reference.look_up("what is Conway's law")
        self.assertIn("Conway's Law", answer)
        self.assertIn("communication structure", answer)

    def test_a_defensive_topic_lists_tools(self) -> None:
        answer = offline_reference.look_up("detection rules for a SIEM")
        self.assertIn("Defensive tools:", answer)
        self.assertTrue("Sigma" in answer or "Wazuh" in answer)

    def test_no_match_is_honest(self) -> None:
        self.assertIn("Nothing in the offline reference", offline_reference.look_up("how do i bake bread"))

    def test_empty_prompts_for_a_topic(self) -> None:
        self.assertIn("Ask about", offline_reference.look_up("   "))


class TokenBudgetTests(unittest.TestCase):
    def test_estimate_grows_with_length(self) -> None:
        self.assertGreater(token_budget.estimate("x" * 400), token_budget.estimate("x" * 40))

    def test_trim_keeps_the_newest_and_the_request(self) -> None:
        messages = [{"role": "user", "content": "x" * 4000}, {"role": "assistant", "content": "y" * 4000},
                    {"role": "user", "content": "the question"}]
        kept = token_budget.trim_messages(messages, budget=80)
        self.assertEqual(kept[-1]["content"], "the question")
        self.assertLess(len(kept), len(messages))

    def test_budget_leaves_room_for_the_reply(self) -> None:
        self.assertEqual(token_budget.budget_for(8192, 1000), 8192 - 1000 - token_budget.RESERVE)
        self.assertGreaterEqual(token_budget.budget_for(1024, 2000), 256)  # never negative


if __name__ == "__main__":
    unittest.main()

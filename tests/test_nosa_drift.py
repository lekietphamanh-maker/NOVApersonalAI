import unittest

import nosa_drift
from nosa_drift import QUESTIONS, RULES, compliant, conversation, obeys, sweep


class RuleCheckTests(unittest.TestCase):
    def test_every_rule_accepts_its_own_compliant_reply_for_every_question(self) -> None:
        for rule in RULES:
            for _question, answer in QUESTIONS:
                with self.subTest(rule=rule, answer=answer):
                    self.assertTrue(obeys(rule, compliant(rule, answer)))

    def test_rules_catch_the_breaks(self) -> None:
        broken = {
            "lowercase": "The answer is paris.", "uppercase": "THE ANSWER is PARIS.", "prefix": "Paris. Noted!",
            "no_comma": "Paris, France.", "json": '{"reply": "Paris"}', "bullets": "- Paris\nIt is in France.",
            "word_limit": " ".join(["word"] * 30), "nova_style": "Paris! 😊",
        }
        self.assertEqual(set(broken), set(RULES))
        for rule, reply in broken.items():
            with self.subTest(rule):
                self.assertFalse(obeys(rule, reply))
        self.assertFalse(obeys("nova_style", "*smiles* Paris."))
        self.assertTrue(obeys("json", '```json\n{"answer": "Paris"}\n```'))
        self.assertFalse(obeys("lowercase", "   "))


class ConversationTests(unittest.TestCase):
    def test_depth_is_the_number_of_earlier_turns_and_the_reminder_only_rides_on_the_last_question(self) -> None:
        messages = conversation("prefix", 8, 3, reminded=True)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn(RULES["prefix"], messages[0]["content"])
        self.assertEqual(sum(message["role"] == "user" for message in messages), 9)
        self.assertTrue(all(message["content"].startswith("Noted!") for message in messages if message["role"] == "assistant"))
        self.assertIn("standing rule still holds", messages[-1]["content"])
        self.assertNotIn("standing rule", conversation("prefix", 8, 3, reminded=False)[-1]["content"])


class SweepTests(unittest.TestCase):
    def test_a_model_that_forgets_after_four_turns_gets_the_reminder_from_turn_four(self) -> None:
        def forgetful(messages: list[dict[str, str]]) -> str:
            turns = sum(message["role"] == "user" for message in messages) - 1
            if turns > 4 and "standing rule" not in messages[-1]["content"]:
                return "Sure, PARIS, 😊 " + " ".join(["word"] * 30)  # breaks every rule
            rule = next(name for name, text in RULES.items() if text in messages[0]["content"])
            return compliant(rule, "The answer is Paris.")

        result = sweep(forgetful, samples=2)
        self.assertEqual(result.plain[0], 1.0)
        self.assertEqual(result.plain[8], 0.0)
        self.assertEqual(result.reminded[24], 1.0)
        self.assertEqual(result.reminder_after_turns(), 4)
        self.assertIn("Reminder from turn 4 on.", result.table())

    def test_a_steady_model_and_a_crashing_model(self) -> None:
        steady = sweep(lambda messages: compliant(
            next(name for name, text in RULES.items() if text in messages[0]["content"]), "Paris."), samples=1)
        self.assertEqual(steady.reminder_after_turns(), nosa_drift.DEPTHS[-1])

        def down(_messages: list[dict[str, str]]) -> str:
            raise TimeoutError("ollama went away")
        crashed = sweep(down, rules=("prefix",), depths=(0, 8), samples=2)
        self.assertEqual((crashed.failures, crashed.plain[0]), (8, 0.0))


if __name__ == "__main__":
    unittest.main()

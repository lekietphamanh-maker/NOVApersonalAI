"""The golden conversations are well-formed and the judge is fair; the live run is NOSA's nightly job."""
import unittest

import tools
from tests.evals.golden import Golden, judge, load

LOCAL_TOOLS = {tool["function"]["name"] for group in (tools.TOOLS, tools.GENERAL_TOOLS, tools.PERSONAL_TOOLS,
                                                      tools.LOCATION_TOOLS) for tool in group}


class GoldenFileTests(unittest.TestCase):
    def test_every_golden_names_real_tools_and_has_a_unique_name(self) -> None:
        goldens = load()
        self.assertGreaterEqual(len(goldens), 10)
        self.assertEqual(len({golden.name for golden in goldens}), len(goldens))
        for golden in goldens:
            with self.subTest(golden.name):
                self.assertTrue(golden.said.strip())
                self.assertLessEqual(set(golden.want_tools) | set(golden.never_tools), LOCAL_TOOLS)


class JudgeTests(unittest.TestCase):
    def test_a_golden_turn_passes(self) -> None:
        sums = Golden("sums", "what is 1847 times 23", want_tools=["calculate"], reply_contains=["42481"])
        self.assertEqual(judge(sums, ["calculate"], "That's 42,481."), [])

    def test_each_way_a_turn_can_go_wrong(self) -> None:
        sums = Golden("sums", "x", want_tools=["calculate"], never_tools=["remember"], reply_contains=["42481"],
                      max_words=5)
        self.assertEqual(judge(sums, ["remember"], "I think it is about forty thousand 😊"),
                         ["didn't use calculate", "must not use remember", "reply lacks '42481'",
                          "reply has 8 words (most 5)", "reply breaks the no-emoji style"])

    def test_any_of_needs_just_one(self) -> None:
        news = Golden("news", "x", want_tools=["web_search", "web"], any_of=True)
        self.assertEqual(judge(news, ["web"], "Here you go."), [])
        self.assertEqual(judge(news, [], "Here you go."), ["didn't use web_search or web"])


if __name__ == "__main__":
    unittest.main()

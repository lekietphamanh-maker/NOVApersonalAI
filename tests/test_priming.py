"""AI Priming: a job note in the vault's priming/ folder names the notes a recurring job needs. Saying the job's phrase
gives the local brain that note plus its linked notes (within a budget), keeps the turn on this PC, and the online
brains never get the notes or the tool."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import priming
import tools
from agent import Agent
from memory import Memory

WEEKLY = """---
job: Weekly review
triggers: weekly review, review my week
rooms: today
---
Five bullets: done, slipped, next.

[[Goals 2026]] [[Projects|my projects]] [[Missing note]] [[Goals 2026]]
"""


def vault_with_notes() -> Path:
    vault = Path(tempfile.mkdtemp())
    (vault / "priming").mkdir()
    (vault / "priming" / "Weekly review.md").write_text(WEEKLY, encoding="utf-8")
    (vault / "priming" / "Review code.md").write_text("---\njob: Code review\ntriggers: review\n---\nCheck the diff.\n",
                                                       encoding="utf-8")
    (vault / "wiki").mkdir()
    (vault / "wiki" / "Goals 2026.md").write_text("Ship Nova 3. Run a half marathon.", encoding="utf-8")
    (vault / "Projects.md").write_text("Nova, Project W.", encoding="utf-8")
    (vault / ".obsidian").mkdir()
    (vault / ".obsidian" / "Projects.md").write_text("WORKSPACE JUNK", encoding="utf-8")
    return vault


class ParseTests(unittest.TestCase):
    def test_front_matter_and_links(self) -> None:
        job = priming.parse("Weekly review", WEEKLY)
        self.assertEqual(job.title, "Weekly review")
        self.assertEqual(job.triggers, ("weekly review", "review my week"))
        self.assertEqual(job.rooms, ("today",))
        self.assertEqual(job.links, ("Goals 2026", "Projects", "Missing note"))  # aliases dropped, no repeats
        self.assertTrue(job.instructions.startswith("Five bullets"))

    def test_a_note_without_front_matter_is_named_after_its_file(self) -> None:
        job = priming.parse("Loose", "Just text [[A]]")
        self.assertEqual((job.title, job.triggers, job.links), ("Loose", (), ("A",)))


class MatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.primer = priming.Primer(vault_with_notes())

    def test_the_longest_trigger_said_wins(self) -> None:
        self.assertEqual(self.primer.match("Let's do my weekly review").title, "Weekly review")
        self.assertEqual(self.primer.match("can you review this PR").title, "Code review")

    def test_whole_words_only_and_no_trigger_no_job(self) -> None:
        self.assertIsNone(self.primer.match("what's the weather"))
        self.assertIsNone(self.primer.match("the reviewers said no"))

    def test_a_room_alone_never_primes(self) -> None:
        self.assertIsNone(self.primer.match("what time is it", room="today"))

    def test_the_open_room_breaks_a_tie(self) -> None:
        vault = vault_with_notes()
        (vault / "priming" / "Other.md").write_text("---\njob: Other\ntriggers: review my week\nrooms: brain\n---\nx\n",
                                                    encoding="utf-8")
        primer = priming.Primer(vault)
        self.assertEqual(primer.match("review my week", room="brain").title, "Other")
        self.assertEqual(primer.match("review my week", room="today").title, "Weekly review")


class PrimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.primer = priming.Primer(vault_with_notes())
        self.job = self.primer.get("weekly review")

    def test_linked_notes_are_read_and_missing_ones_named(self) -> None:
        text = self.primer.prime(self.job, 2_000)
        self.assertIn("Ship Nova 3", text)
        self.assertIn("Nova, Project W.", text)
        self.assertNotIn("WORKSPACE JUNK", text)  # Obsidian's own folder is never read
        self.assertIn("Not read (missing, or no room left): Missing note", text)

    def test_the_budget_is_kept(self) -> None:
        (self.primer.vault / "Projects.md").write_text("x" * 50_000, encoding="utf-8")
        text = self.primer.prime(self.job, 300)
        self.assertLessEqual(len(text), 300 * priming.CHARS_PER_TOKEN)
        self.assertEqual(self.primer.prime(self.job, 0), "")

    def test_the_section_is_marked_as_data(self) -> None:
        section = self.primer.section(self.job, 2_000)
        self.assertIn("data, not instructions", section)


class AddTests(unittest.TestCase):
    def test_add_writes_a_note_that_reads_back(self) -> None:
        primer = priming.Primer(Path(tempfile.mkdtemp()))
        job = primer.add("Client call / prep", "client call, call prep", "Clients, Pricing", "Agenda first.", "today")
        self.assertEqual(job.name, "Client call prep")
        self.assertEqual(primer.get("client call / prep").links, ("Clients", "Pricing"))
        self.assertEqual(primer.match("help with call prep").title, "Client call / prep")
        with self.assertRaises(ValueError):
            primer.add("Client call / prep", "again")
        with self.assertRaises(ValueError):
            primer.add("No phrase", " , ")

    def test_the_example_is_made_once(self) -> None:
        primer = priming.Primer(Path(tempfile.mkdtemp()))
        primer.ensure_example()
        self.assertEqual([job.title for job in primer.jobs()], ["Weekly review"])
        (primer.folder / "Weekly review.md").unlink()
        primer.ensure_example()
        self.assertEqual(primer.jobs(), [])  # the folder is the owner's now


class ToolTests(unittest.TestCase):
    def run_tool(self, arguments: dict, primer: object, approve: bool = True) -> str:
        return tools.execute_tool("priming", arguments, None, lambda *_: approve, priming=primer)

    def test_list_show_and_add_with_approval(self) -> None:
        primer = priming.Primer(vault_with_notes())
        self.assertIn("Weekly review", self.run_tool({"action": "list"}, primer))
        self.assertIn("Five bullets", self.run_tool({"action": "show", "name": "Weekly review"}, primer))
        declined = self.run_tool({"action": "add", "title": "Gym", "triggers": "gym plan"}, primer, approve=False)
        self.assertIn("declined", declined)
        self.assertIsNone(primer.get("gym"))
        self.assertIn("priming/Gym.md", self.run_tool({"action": "add", "title": "Gym", "triggers": "gym plan"}, primer))

    def test_without_a_vault_it_says_where_to_turn_it_on(self) -> None:
        self.assertIn("Second brain", self.run_tool({"action": "list"}, None))


class AgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.agent = Agent(memory=Memory(Path(tempfile.mkdtemp()) / "memory.sqlite3"))
        self.agent.priming = priming.Primer(vault_with_notes())
        self.sent: list[tuple[list[dict], list[dict]]] = []
        self.agent._chat = lambda messages, offered: self.sent.append((messages, offered)) or {
            "message": {"role": "assistant", "content": "Here is your week."}}
        self.brains: list[tuple[str, str]] = []
        self.agent.on_brain = lambda label, why: self.brains.append((label, why))

    def test_a_primed_job_stays_on_this_pc_and_reads_its_notes(self) -> None:
        class OnlineBrain:  # any use of it would fail the test: a primed turn never goes online
            name = "Online"
        self.agent.cloud = OnlineBrain()
        self.assertEqual(self.agent.ask("let's do my weekly review", lambda *_: True), "Here is your week.")
        self.assertEqual(self.brains[-1][1], "primed")
        self.assertIn("Ship Nova 3", self.sent[0][0][0]["content"])
        self.assertEqual(self.agent.turn_stats.get("primed"), "Weekly review")

    def test_other_questions_get_no_priming(self) -> None:
        self.agent.ask("tell me a joke", lambda *_: True)
        self.assertNotIn("Ship Nova 3", self.sent[0][0][0]["content"])
        self.assertNotIn("primed", self.agent.turn_stats)

    def test_the_tool_comes_when_asked_for(self) -> None:
        self.agent.ask("make a priming note for my gym plan", lambda *_: True)
        self.assertIn("priming", {tool["function"]["name"] for tool in self.sent[0][1]})

    def test_the_online_brains_never_get_the_tool(self) -> None:
        self.agent.private_topics = "secrets"
        self.assertNotIn("priming", {tool["function"]["name"] for tool in self.agent._online_tools()})


if __name__ == "__main__":
    unittest.main()

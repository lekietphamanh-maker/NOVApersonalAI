from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import memory as memory_module  # noqa: E402
from memory import Memory  # noqa: E402

DAY = 86_400.0


def held(memory: Memory) -> list[str]:
    return [item["fact"] for item in memory.list_facts()]


class ConfidenceTests(unittest.TestCase):
    def test_evidence_for_raises_it_against_lowers_it_and_time_halves_it(self) -> None:
        start = "2026-01-01 00:00:00"
        now = memory_module._epoch(start)
        once, thrice = memory_module.confidence(1, 0, start, now), memory_module.confidence(3, 0, start, now)
        self.assertLess(once, thrice)
        self.assertLess(memory_module.confidence(3, 2, start, now), thrice)
        later = memory_module.confidence(1, 0, start, now + memory_module.HALF_LIFE_DAYS * DAY)
        self.assertAlmostEqual(later, once / 2, places=2)


class BeliefTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "m.sqlite3"
        self.memory = Memory(self.path)

    def facts_table(self) -> list[tuple]:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            return connection.execute("SELECT fact, support, against, retired_at IS NOT NULL FROM facts ORDER BY id").fetchall()

    def test_saying_it_again_is_support_and_forget_retires_without_deleting(self) -> None:
        self.memory.add_fact("I prefer aisle seats")
        self.memory.add_fact("i prefer AISLE seats")
        self.assertEqual(self.memory.list_facts()[0]["support"], 2)
        self.assertEqual(self.memory.forget_facts("aisle seats"), ["I prefer aisle seats"])
        self.assertEqual(held(self.memory), [])
        self.assertEqual(self.facts_table(), [("I prefer aisle seats", 2, 0, 1)])
        self.assertEqual([item["fact"] for item in self.memory.retired_facts()], ["I prefer aisle seats"])
        self.memory.add_fact("I prefer aisle seats")  # remembered again: back, with its history
        self.assertEqual(self.facts_table(), [("I prefer aisle seats", 3, 0, 0)])

    def test_the_hud_cross_retires_too(self) -> None:
        fact_id = self.memory.add_fact("My dog is called Mochi")
        self.memory.delete_fact(fact_id)
        self.assertEqual(held(self.memory), [])
        self.assertEqual(len(self.facts_table()), 1)

    def test_remembering_the_opposite_retires_the_old_belief_with_evidence_against(self) -> None:
        self.memory.add_fact("Likes jazz")
        self.memory.add_fact("Doesn't like jazz")
        self.assertEqual(held(self.memory), ["Doesn't like jazz"])
        self.assertEqual(self.facts_table(), [("Likes jazz", 1, 1, 1), ("Doesn't like jazz", 1, 0, 0)])

    def test_a_suggestion_can_support_or_contest_but_never_save_or_retire(self) -> None:
        self.memory.add_fact("Works nights")
        self.assertIsNone(self.memory.suggest_fact("works nights"))
        self.assertIsNotNone(self.memory.suggest_fact("No longer works nights"))
        self.assertEqual(self.facts_table(), [("Works nights", 2, 1, 0)])
        self.assertEqual(held(self.memory), ["Works nights"])

    def test_the_least_confident_facts_lose_their_prompt_slot_first(self) -> None:
        for number in range(4):
            self.memory.add_fact(f"Fact {number}")
        with closing(sqlite3.connect(self.path)) as connection, connection:  # fact 0 was last said three years ago
            connection.execute("UPDATE facts SET supported_at = '2023-01-01 00:00:00' WHERE fact = 'Fact 0'")
        self.memory.add_fact("Fact 3")
        self.assertEqual([item["fact"] for item in self.memory.list_facts(limit=3)], ["Fact 1", "Fact 2", "Fact 3"])
        self.assertEqual(len(self.memory.list_facts()), 4)  # faded, never dropped on its own

    def test_memory_from_before_beliefs_is_migrated_once_and_kept(self) -> None:
        old = Path(self.folder.name) / "old.sqlite3"
        with closing(sqlite3.connect(old)) as connection, connection:
            connection.execute("CREATE TABLE facts (id INTEGER PRIMARY KEY AUTOINCREMENT, fact TEXT NOT NULL, "
                               "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            connection.execute("INSERT INTO facts(fact) VALUES ('Studies at UNCW')")
        Memory(old)
        migrated = Memory(old)  # a second start changes nothing
        self.assertEqual([(item["fact"], item["support"], item["against"]) for item in migrated.list_facts()],
                         [("Studies at UNCW", 1, 0)])
        self.assertGreater(migrated.list_facts()[0]["confidence"], 0.5)

    def test_a_forget_on_the_other_pc_retires_here_and_a_later_remember_brings_it_back(self) -> None:
        from pc_sync import SharedMemory

        vault = Path(self.folder.name) / "vault"
        desktop, laptop = Memory(Path(self.folder.name) / "d.sqlite3"), Memory(Path(self.folder.name) / "l.sqlite3")
        desktop.shared, laptop.shared = SharedMemory(vault, "DESKTOP"), SharedMemory(vault, "LAPTOP")
        desktop.add_fact("Studies at UNCW")
        laptop.merge_shared()
        laptop.forget_facts("UNCW")
        self.assertEqual(desktop.merge_shared(), 1)
        self.assertEqual(held(desktop), [])
        self.assertEqual([item["fact"] for item in desktop.retired_facts()], ["Studies at UNCW"])
        laptop.add_fact("Studies at UNCW")
        self.assertEqual(desktop.merge_shared(), 1)
        self.assertEqual(held(desktop), ["Studies at UNCW"])
        self.assertEqual(desktop.merge_shared(), 0)


if __name__ == "__main__":
    unittest.main()

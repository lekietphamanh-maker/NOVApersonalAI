"""Each orbit room's manager: the persona note is only added while a room is open, the room's own tools are always
offered inside it, and an unknown room is a no-op (Nova stays herself at home)."""
from __future__ import annotations

import unittest

import rooms
from tool_selection import for_question


def fake_tools(*names: str) -> list[dict]:
    return [{"type": "function", "function": {"name": name}} for name in names]


class RoomsTests(unittest.TestCase):
    def test_no_room_adds_nothing(self) -> None:
        self.assertEqual(rooms.persona_note(None), "")
        self.assertEqual(rooms.persona_note("nope"), "")
        self.assertEqual(rooms.tool_names(None), ())

    def test_persona_names_the_agent_and_room(self) -> None:
        note = rooms.persona_note("brain")
        self.assertIn("Memo", note)            # the agent's short name
        self.assertIn("Brain room", note)
        self.assertIn("second brain", note.lower())

    def test_each_room_has_an_agent_identity_and_real_tools(self) -> None:
        for room_id, room in rooms.ROOMS.items():
            self.assertTrue(room.agent.strip(), room_id)
            self.assertTrue(room.title.strip(), room_id)
            self.assertTrue(room.personality.strip(), room_id)
            self.assertTrue(room.focus.strip(), room_id)
            self.assertTrue(room.tools, room_id)

    def test_open_room_tools_are_offered_without_the_keyword(self) -> None:
        offered = fake_tools("calculate", "satellite_map", "route", "second_brain")
        # "what's the time" names no map words, but the open World room keeps its map tools on hand.
        picked = {tool["function"]["name"] for tool in for_question("what's the time", offered, False, rooms.tool_names("world"))}
        self.assertIn("satellite_map", picked)
        self.assertIn("route", picked)
        self.assertNotIn("second_brain", picked)  # a Brain-room tool: not offered from the World room

    def test_without_a_room_the_same_question_keeps_them_out(self) -> None:
        offered = fake_tools("calculate", "satellite_map")
        picked = {tool["function"]["name"] for tool in for_question("what's the time", offered, False, rooms.tool_names(None))}
        self.assertNotIn("satellite_map", picked)


if __name__ == "__main__":
    unittest.main()

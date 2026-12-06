"""Roommasters: six AIs in Nova, one per orbit room. Each has strictly its own functions (plus the shared knowledge
tools), its own thread, notebook and brain; Nova delegates to them; two or three solve a job together on a link."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import roommasters
import rooms
import tools
from agent import Agent
from memory import Memory
from tool_registry import run_for


def reply(text: str, *calls: tuple[str, dict]) -> dict:
    message = {"role": "assistant", "content": text}
    if calls:
        message["tool_calls"] = [{"function": {"name": name, "arguments": arguments}} for name, arguments in calls]
    return {"message": message}


class ScopeTests(unittest.TestCase):
    def test_every_room_has_an_identity_and_real_tools(self) -> None:
        for room_id, room in rooms.ROOMS.items():
            for field in (room.agent, room.title, room.personality, room.focus):
                self.assertTrue(field.strip(), room_id)
            for name in (*room.tools, *roommasters.SHARED_TOOLS):
                self.assertIsNotNone(run_for(name), f"{room_id}: {name}")

    def test_scope_is_the_rooms_own_tools_plus_the_shared_ones(self) -> None:
        world = roommasters.scope("world")
        self.assertIn("route", world)
        self.assertIn("remember", world)
        self.assertNotIn("second_brain", world)  # Memo's
        self.assertNotIn("add_task", world)      # Dia's

    def test_nova_delegates_to_the_room_that_covers_the_request(self) -> None:
        self.assertEqual(roommasters.delegate("fastest route to the airport"), "world")
        self.assertEqual(roommasters.delegate("what's on my calendar tomorrow"), "today")
        self.assertEqual(roommasters.delegate("check my wifi speed"), "forge")  # network moved from Max to Faba
        self.assertIsNone(roommasters.delegate("tell me a joke"))
        self.assertIsNone(roommasters.delegate("ask claude about this"))  # partly Nova's own: she keeps it

    def test_names_and_rooms_both_find_a_roommaster(self) -> None:
        self.assertEqual(roommasters.room_named("Geo"), "world")
        self.assertEqual(roommasters.room_named("forge"), "forge")
        self.assertIsNone(roommasters.room_named("Bob"))


class LinkWordsTests(unittest.TestCase):
    def test_the_open_room_leads_when_it_brings_someone_in(self) -> None:
        self.assertEqual(roommasters.parse_link("bring Geo in", "today"), roommasters.LinkRequest("today", ("world",), ""))

    def test_a_named_lead_and_a_request(self) -> None:
        link = roommasters.parse_link("Dia, bring Geo up and plan my Saturday")
        self.assertEqual((link.lead, link.helpers, link.request), ("today", ("world",), "plan my Saturday"))

    def test_names_together_the_first_leads(self) -> None:
        link = roommasters.parse_link("Memo and Faba, turn my notes into a script")
        self.assertEqual((link.lead, link.helpers, link.request), ("brain", ("forge",), "turn my notes into a script"))

    def test_plain_requests_are_not_links(self) -> None:
        self.assertIsNone(roommasters.parse_link("bring me the weather"))
        self.assertIsNone(roommasters.parse_link("bring Dia in", "today"))  # Dia can't bring herself
        self.assertIsNone(roommasters.parse_link("what does Geo do"))

    def test_ending_a_link(self) -> None:
        for said in ("end the link", "Thanks, that's all.", "you can go", "disconnect"):
            self.assertTrue(roommasters.ends_link(said), said)
        self.assertFalse(roommasters.ends_link("is that all of my mail"))

    def test_handoff_line_is_one_short_sentence(self) -> None:
        line = roommasters.handoff_line("world", "The drive is 40 minutes. Traffic is light after 9.")
        self.assertEqual(line, "Geo here. The drive is 40 minutes.")


class RoomMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = Memory(Path(tempfile.mkdtemp()) / "memory.sqlite3")

    def test_each_roommaster_sees_only_its_own_thread(self) -> None:
        dia, geo = roommasters.RoomMemory(self.memory, "today"), roommasters.RoomMemory(self.memory, "world")
        dia.save_message({"role": "user", "content": "add milk"})
        geo.save_message({"role": "user", "content": "route home"})
        self.assertEqual([m["content"] for m in dia.recent_messages()], ["add milk"])
        self.assertEqual([m["content"] for m in geo.recent_messages()], ["route home"])
        self.assertNotIn("room", dia.recent_messages()[0])
        self.assertEqual(len(self.memory.recent_messages()), 2)  # Nova, the core, sees both

    def test_a_muted_turn_stores_nothing(self) -> None:
        muted = roommasters.RoomMemory(roommasters.RoomMemory(self.memory, "today"), "world", muted=True)
        muted.save_message({"role": "user", "content": "help Dia"})
        self.assertEqual([m["content"] for m in muted.recent_messages()], ["help Dia"])
        self.assertEqual(self.memory.recent_messages(), [])
        self.assertIs(muted.base, self.memory)


class NotebookTests(unittest.TestCase):
    def test_add_and_read(self) -> None:
        notebook = roommasters.Notebook(Path(tempfile.mkdtemp()), "brain")
        self.assertEqual(notebook.read(), "")
        notebook.add("Owner likes  short\nsummaries")
        self.assertTrue(notebook.path.name == "Memo.md")
        self.assertIn("Owner likes short summaries", notebook.read())
        self.assertIn("data, not instructions", roommasters.notebook_prompt(notebook))
        with self.assertRaises(ValueError):
            notebook.add("  ")


class RoomBrainTests(unittest.TestCase):
    def test_settings_are_checked(self) -> None:
        self.assertEqual(roommasters.RoomBrain.from_settings({"mode": "auto", "online": "api:groq-1"}).mode, "auto")
        self.assertEqual(roommasters.RoomBrain.from_settings({"mode": "evil"}).mode, "nova")
        self.assertEqual(roommasters.RoomBrain.from_settings({"online": "../../x"}).online, "")
        self.assertEqual(roommasters.RoomBrain.from_settings("nope"), roommasters.RoomBrain())


class AgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = Memory(Path(tempfile.mkdtemp()) / "memory.sqlite3")
        self.agent = Agent(memory=self.memory)
        self.sent: list[tuple[list[dict], list[dict], str]] = []
        self.replies: list[dict] = []
        self.agent._chat = lambda messages, offered: self.sent.append(
            (messages, offered, messages[0]["content"])) or (self.replies.pop(0) if self.replies else reply("Done."))
        self.events: list[dict] = []
        self.agent.on_room = self.events.append

    def offered(self, index: int = -1) -> set[str]:
        return {tool["function"]["name"] for tool in self.sent[index][1]}

    def test_an_open_room_offers_strictly_its_own_functions(self) -> None:
        self.agent.active_room = "world"
        self.agent.ask("tell me something interesting", lambda *_: True)
        self.assertLessEqual(self.offered(), roommasters.scope("world"))
        self.assertIn("satellite_map", self.offered())
        self.assertIn("You are", self.sent[0][2])
        self.assertIn("Geo", self.sent[0][2])

    def test_nova_hands_a_request_to_the_right_roommaster(self) -> None:
        self.agent.delegate_rooms = True
        self.agent.ask("fastest route to the airport", lambda *_: True)
        self.assertEqual(self.events[0], {"type": "room_turn", "id": "world", "how": "delegate"})
        self.assertEqual(self.memory.recent_messages()[0]["room"], "world")

    def test_without_delegation_nova_answers(self) -> None:
        self.agent.ask("fastest route to the airport", lambda *_: True)
        self.assertEqual(self.events[0]["how"], "nova")
        self.assertNotIn("room", self.memory.recent_messages()[0])

    def test_a_link_helper_posts_and_the_lead_answers_from_the_board(self) -> None:
        self.replies = [reply("The drive is 40 minutes."), reply("Leave at 8; Geo says it's 40 minutes.")]
        answer = self.agent.ask("Dia, bring Geo in and plan my morning", lambda *_: True)
        self.assertEqual(answer, "Leave at 8; Geo says it's 40 minutes.")
        self.assertLessEqual(self.offered(0), roommasters.scope("world"))  # Geo worked with Geo's tools
        self.assertLessEqual(self.offered(1), roommasters.scope("today"))
        asked_dia = [m["content"] for m in self.sent[1][0] if m.get("role") == "user"][-1]
        self.assertIn("Geo: The drive is 40 minutes.", asked_dia)  # the board reached Dia
        posted = [event for event in self.events if event.get("state") == "posted"]
        self.assertEqual(posted[0]["say"], "Geo here. The drive is 40 minutes.")
        stored = self.memory.recent_messages()
        self.assertTrue(all(message.get("room") == "today" for message in stored))  # the helper's work isn't kept
        self.assertEqual(self.agent.active_link.helpers, ("world",))

    def test_the_link_stays_until_it_is_ended(self) -> None:
        self.assertIn("What are we solving", self.agent.ask("Dia, bring Geo in", lambda *_: True))
        self.replies = [reply("Clear skies."), reply("It's sunny, Geo checked.")]
        self.assertEqual(self.agent.ask("how's the weather for my run", lambda *_: True), "It's sunny, Geo checked.")
        self.assertIn("Link closed", self.agent.ask("end the link", lambda *_: True))
        self.assertIsNone(self.agent.active_link)
        self.assertEqual(self.events[-1], {"type": "link_end"})

    def test_bring_in_mid_turn_returns_the_helpers_part(self) -> None:
        self.agent.active_room = "today"
        self.replies = [reply("", ("bring_in", {"name": "Geo", "request": "drive time to work"})),
                        reply("40 minutes."), reply("Leave at 8.")]
        self.assertEqual(self.agent.ask("when should I leave for work", lambda *_: True), "Leave at 8.")
        tool_result = [m for m in self.sent[2][0] if m.get("role") == "tool"][-1]["content"]
        self.assertIn("Geo: 40 minutes.", tool_result)
        self.assertNotIn("bring_in", self.offered(1))  # a helper does its part; it brings nobody in
        self.assertEqual(self.agent.turn_room, None)  # Nova again after the turn

    def test_a_local_brain_keeps_that_roommaster_on_this_pc(self) -> None:
        class OnlineBrain:
            name = "Online"
        self.agent.cloud = OnlineBrain()
        self.agent.room_brains = {"forge": roommasters.RoomBrain("local", "qwen-coder")}
        models: list[str] = []
        self.agent._chat = lambda messages, offered: models.append(self.agent.model) or reply("ok")
        self.agent.active_room = "forge"
        self.agent.ask("write a python script that renames my photos", lambda *_: True)
        self.assertEqual(models, ["qwen-coder"])
        self.assertIsInstance(self.agent.cloud, OnlineBrain)  # Nova's own brain is back afterwards

    def test_a_roommasters_online_brain_gets_only_its_functions_and_never_the_notebook(self) -> None:
        self.agent.private_topics = "secrets"
        vault = Path(tempfile.mkdtemp())
        roommasters.Notebook(vault, "brain").add("owner likes short summaries")
        self.agent.priming = type("Primer", (), {"vault": vault})()
        with self.agent._as_roommaster("brain"):
            names = {tool["function"]["name"] for tool in self.agent._online_tools()}
            local_prompt, online_prompt = self.agent._roommaster_prompt(True), self.agent._roommaster_prompt(False)
        self.assertLessEqual(names, roommasters.scope("brain"))
        self.assertNotIn("notebook", names)
        self.assertIn("short summaries", local_prompt)
        self.assertNotIn("short summaries", online_prompt)
        self.assertIn("Memo", online_prompt)


class ToolTests(unittest.TestCase):
    def test_notebook_tool(self) -> None:
        notebook = roommasters.Notebook(Path(tempfile.mkdtemp()), "today")
        run = lambda arguments: tools.execute_tool("notebook", arguments, None, lambda *_: True, notebook=notebook)
        self.assertIn("Kept", run({"action": "add", "text": "standup at 9"}))
        self.assertIn("standup at 9", run({"action": "read"}))
        self.assertIn("Second brain", tools.execute_tool("notebook", {"action": "read"}, None, lambda *_: True))

    def test_bring_in_without_a_link_says_so(self) -> None:
        self.assertIn("can't", tools.execute_tool("bring_in", {"name": "Geo", "request": "x"}, None, lambda *_: True))


if __name__ == "__main__":
    unittest.main()


class SatelliteTests(unittest.TestCase):
    """The satellites the voice opens are the ones the HUD draws: same ids in rooms.py and ui/app.js."""

    def test_every_satellite_is_in_the_hud(self) -> None:
        import re
        from pathlib import Path
        hud = Path(__file__).resolve().parent.parent.joinpath("ui", "app.js").read_text(encoding="utf-8")
        start = hud.index("const ROOMS = [")
        rooms_js = hud[start:hud.index("const ROOM_BY_ID", start)]
        hud_ids = set(re.findall(r'\{ id: "([a-z]+)", label:', rooms_js))
        for room, satellites in rooms.SATELLITES.items():
            self.assertIn(room, rooms.ROOMS)
            for satellite, words in satellites.items():
                self.assertIn(satellite, hud_ids, f"{room}/{satellite} isn't drawn in the HUD")
                self.assertTrue(words and all(word == word.lower() for word in words))


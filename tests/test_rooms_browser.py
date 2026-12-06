"""The living rooms in a real browser with the real createRoomWorld: every Roommaster's room draws its avatar, scenery and
satellites without errors, the six Roommasters in 3D (three.js); the satellites ride their orbits; a question satellite asks the Roommaster and the room
stays; a view satellite flies in, opens its view and docks the avatar in the corner, and the room comes back when the
view closes; a tool the Roommaster runs flares its satellite; a link shows both Roommasters. (Edge on Windows,
Chromium elsewhere.)"""
from __future__ import annotations

import os
import unittest

from tests.bench_browser import ORIGIN, browser_page
from tests.test_web_tasks import _browser_available

ROOMS = {
    "today": ("Dia", "255, 178, 77"), "brain": ("Memo", "155, 123, 255"), "world": ("Geo", "73, 182, 255"),
    "vision": ("Iris", "76, 245, 181"), "forge": ("Faba", "255, 138, 48"), "max": ("Max", "255, 59, 92"),
}
HARNESS = """<!doctype html><meta charset="utf-8"><title>rooms harness</title>
<link rel="stylesheet" href="/hud.css"><body style="--bar-h: 40px">
<div id="room-stage" class="room-stage" hidden></div>
<script type="module">
  import { createRoomWorld } from "/roomworld.js";
  const rooms = Object.fromEntries(Object.entries(%s).map(([id, [name, rgb]]) =>
    [id, { id, name, rgb, title: name.split("").join(".") + " · Test", tagline: "" }]));
  window.calls = []; window.viewOpen = false;
  const satellites = (id) => [
    { id: "view", label: "View", open: () => { window.calls.push(["open", id]); window.viewOpen = true; }, tools: ["world"] },
    { id: "question", label: "Question", ask: "What's up?", tools: ["weather"] },
    { id: "now", label: "Now", stay: true, open: () => window.calls.push(["stay", id]), tools: [] },
    ...(id === "max" ? [{ id: "sentry", label: "Sentry", avatar: "sentry", rgb: "255, 140, 40", open: () => {}, tools: [] }] : []),
  ];
  const state = { roommasters: { rooms: {}, online: [], voices: [] }, model: { installed: [] }, tasks: ["Buy milk"], timers: [] };
  const world = createRoomWorld(document.getElementById("room-stage"), {
    act: (...args) => window.calls.push(["act", ...args]), getState: () => state, rooms,
    ask: (text) => window.calls.push(["ask", text]), onClose: () => {}, isCovered: () => window.viewOpen,
    closeViews: () => { window.viewOpen = false; }, onVision: () => {} });
  window.openRoom = (id) => { world.open(rooms[id], satellites(id), document.createElement("button"));
    document.getElementById("room-stage").hidden = false; };
  window.world = world;
  window.ready = true;
</script>""" % repr({room: list(value) for room, value in ROOMS.items()}).replace("'", '"')


@unittest.skipUnless(_browser_available(), "needs Playwright and Edge (Windows) or a Chromium")
class LivingRoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._browser = browser_page({"/rooms.html": HARNESS})
        cls.page, cls.problems = cls._browser.__enter__()
        cls.page.goto(f"{ORIGIN}/rooms.html")
        cls.page.wait_for_function("window.ready")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._browser.__exit__(None, None, None)

    def setUp(self) -> None:
        self.problems.clear()
        self.page.evaluate("window.calls = []; window.viewOpen = false")

    def open(self, room: str) -> None:
        self.page.evaluate(f"window.openRoom('{room}')")
        self.page.wait_for_timeout(400)  # a few frames: the orbits place the satellites

    def tap(self, selector: str) -> None:
        # the satellites fly every frame, so Playwright never sees them "stable"; a real tap holds them (pointerenter)
        self.page.evaluate("(selector) => document.querySelector(selector).click()", selector)

    def satellite_positions(self) -> list[tuple[float, float]]:
        return self.page.evaluate("""[...document.querySelectorAll('.rw-sat')].map((button) => {
            const box = button.getBoundingClientRect(); return [box.x + box.width / 2, box.y + box.height / 2]; })""")

    def test_every_room_lives_without_errors(self) -> None:
        shots = os.environ.get("NOVA_ROOM_SHOTS")
        for room, (name, _rgb) in ROOMS.items():
            with self.subTest(room=room):
                self.open(room)
                self.assertEqual(self.page.inner_text(".rs-name"), name)
                self.assertNotIn("null", self.page.inner_text("#room-stage"))
                self.assertEqual(self.page.locator(".rw-sat").count(), 4 if room == "max" else 3)
                first = self.satellite_positions()
                self.page.wait_for_timeout(500)
                self.assertNotEqual(first, self.satellite_positions(), "the satellites fly round")
                if shots:
                    self.page.wait_for_timeout(2800)  # Memo's stardust takes ~3 s to assemble
                    self.page.screenshot(path=os.path.join(shots, f"room-{room}.png"))
        self.assertEqual(self.problems, [])

    def test_roommasters_are_drawn_in_3d(self) -> None:
        for room in ROOMS:
            with self.subTest(room=room):
                self.open(room)
                self.page.wait_for_function("""() => { const art = document.querySelector('.rw-core.big canvas.rs-avatar');
                    return art && art.dataset.avatar === '3d' && art.width > 50; }""", timeout=20000)
        self.assertEqual(self.problems, [])

    def test_question_satellite_asks_and_the_room_stays(self) -> None:
        self.open("world")
        self.tap(".rw-sat[data-sat=question]")
        self.tap(".rw-sat[data-sat=now]")
        self.assertEqual(self.page.evaluate("window.calls"), [["ask", "What's up?"], ["stay", "world"]])
        self.assertFalse(self.page.evaluate("window.world.isDocked()"))

    def test_view_satellite_docks_and_the_room_returns(self) -> None:
        self.open("world")
        self.tap(".rw-sat[data-sat=view]")
        self.page.wait_for_function("window.world.isDocked()")
        self.assertEqual(self.page.evaluate("window.calls"), [["open", "world"]])
        self.assertTrue(self.page.is_visible(".rw-core.big"))
        self.assertFalse(self.page.is_visible(".rw-status"))
        self.page.evaluate("window.viewOpen = false")  # the view closed
        self.page.wait_for_function("!window.world.isDocked()", timeout=5000)
        self.assertTrue(self.page.is_visible(".rw-status"))

    def test_tapping_the_docked_avatar_closes_the_view(self) -> None:
        self.open("brain")
        self.tap(".rw-sat[data-sat=view]")
        self.page.wait_for_function("window.world.isDocked()")
        self.tap(".rw-core.big")
        self.assertFalse(self.page.evaluate("window.viewOpen || window.world.isDocked()"))

    def test_a_tool_flares_its_satellite(self) -> None:
        self.open("world")
        self.page.evaluate("""window.world.event({ type: 'room_turn', id: 'world' });
            window.world.event({ type: 'room_step', id: 'world', tool: 'weather', text: 'Sunny, 21 degrees' })""")
        self.assertIn("flare", self.page.get_attribute(".rw-sat[data-sat=question]", "class"))
        self.assertIn("LIVE", self.page.inner_text(".rw-status"))
        self.assertIn("Sunny", self.page.inner_text(".rw-status"))

    def test_a_link_shows_both_roommasters(self) -> None:
        self.open("today")
        self.page.evaluate("window.world.event({ type: 'link_start', lead: 'today', helpers: ['world'] })")
        self.assertEqual(self.page.locator(".rs-panel").count(), 2)
        self.page.evaluate("window.world.event({ type: 'link_post', id: 'world', state: 'posted', text: 'Rain at 5' })")
        self.assertIn("Rain at 5", self.page.inner_text(".rs-board"))
        self.page.evaluate("window.world.event({ type: 'link_end' })")
        self.assertEqual(self.page.inner_text(".rs-name"), "Dia")
        self.assertEqual(self.problems, [])


if __name__ == "__main__":
    unittest.main()

"""Creative mode's real page in a real browser, served by Nova's own CreativeServer, with the browser's stand-in camera:
the page loads (one missing export stopped it for days in v2.15), the camera starts, and Nova's commands reach it.
(Edge on Windows, Chromium elsewhere.)"""
from __future__ import annotations

import os
import sys
import unittest

import creative_mode
from tests.bench_browser import GL_ARGS
from tests.test_web_tasks import _browser_available

CAMERA_ARGS = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"]


@unittest.skipUnless(_browser_available(), "needs Playwright and Edge (Windows) or a Chromium")
class CreativePageTests(unittest.TestCase):
    def test_the_page_loads_starts_the_camera_and_follows_nova(self) -> None:
        from playwright.sync_api import sync_playwright

        server = creative_mode.CreativeServer()
        self.addCleanup(server.stop)
        url = server.start()
        path = os.environ.get("NOVA_BROWSER") or (None if sys.platform == "win32" else "/opt/pw-browsers/chromium")
        with sync_playwright() as playwright:
            options = {"headless": True, "args": GL_ARGS + CAMERA_ARGS}
            browser = (playwright.chromium.launch(executable_path=path, **options) if path
                       else playwright.chromium.launch(channel="msedge", **options))
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                errors: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.set_default_timeout(60000)  # three.js draws in software on a busy runner
                # No tracker models: in software they hold the page for minutes, and a stand-in camera has no hands to
                # find. Their failure must still leave a working page (the mouse moves the holograms).
                page.route("**/vendor/models/**", lambda route: route.abort())
                page.goto(url)
                self.assertEqual(errors, [])  # a module that fails to load says so before the load event
                page.wait_for_function("window.creative && document.getElementById('camera').videoWidth > 0")
                self.assertTrue(page.locator("#camera-error").is_hidden())
                page.wait_for_function("window.creative.trackingError !== null")
                before = page.evaluate("window.creative.objects.length")
                server.send({"action": "add", "shape": "cube"})
                page.wait_for_function(f"window.creative.objects.length > {before}")
                server.send({"action": "hand_music", "on": True})
                page.wait_for_function("!document.getElementById('handmusic-panel').hidden")
                self.assertTrue(server.active)
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_iris_holo_ar_opens_with_the_hand_in_front_and_the_hologram_on_the_palm(self) -> None:
        from playwright.sync_api import sync_playwright

        server = creative_mode.CreativeServer()
        self.addCleanup(server.stop)
        url = server.start()
        path = os.environ.get("NOVA_BROWSER") or (None if sys.platform == "win32" else "/opt/pw-browsers/chromium")
        with sync_playwright() as playwright:
            options = {"headless": True, "args": GL_ARGS + CAMERA_ARGS}
            browser = (playwright.chromium.launch(executable_path=path, **options) if path
                       else playwright.chromium.launch(channel="msedge", **options))
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                errors: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.set_default_timeout(60000)
                page.route("**/vendor/models/**", lambda route: route.abort())
                page.goto(url + "#holo=1")
                page.wait_for_function("window.creative && window.creative.holoAr")
                self.assertEqual(page.evaluate("[window.creative.holoAr.anchor, window.creative.holoAr.occlusion]"), ["palm", True])
                self.assertTrue(page.locator("#holo-tip").is_visible())
                self.assertEqual(page.text_content("#anchor"), "Anchor: Palm")
                server.send({"action": "anchor", "target": "object"})
                page.wait_for_function("window.creative.holoAr.anchor === 'object'")
                server.send({"action": "hand_occlusion", "on": False})
                page.wait_for_function("window.creative.holoAr.occlusion === false")
                server.send({"action": "anchor", "target": "off"})
                page.wait_for_function("window.creative.holoAr.anchor === null")
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_holograms_throw_turn_to_particles_reshape_recolour_and_loop(self) -> None:
        from playwright.sync_api import sync_playwright

        server = creative_mode.CreativeServer()
        self.addCleanup(server.stop)
        url = server.start()
        path = os.environ.get("NOVA_BROWSER") or (None if sys.platform == "win32" else "/opt/pw-browsers/chromium")
        shots = os.environ.get("NOVA_ROOM_SHOTS")
        with sync_playwright() as playwright:
            options = {"headless": True, "args": GL_ARGS + CAMERA_ARGS}
            browser = (playwright.chromium.launch(executable_path=path, **options) if path
                       else playwright.chromium.launch(channel="msedge", **options))
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                errors: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.set_default_timeout(60000)
                page.route("**/vendor/models/**", lambda route: route.abort())
                page.goto(url)
                page.wait_for_function("window.creative && window.creative.objects.length === 1")
                state = lambda: page.evaluate("window.creative.holoTools.state")  # noqa: E731
                where = lambda: page.evaluate("""(() => { const o = window.creative.objects[0].position;
                    return [o.x, o.y, o.z]; })()""")  # noqa: E731
                center = page.evaluate("""(() => { const o = window.creative.objects[0]; const v = o.position.clone();
                    v.project(window.creative.camera); return [(v.x + 1) / 2 * innerWidth, (1 - v.y) / 2 * innerHeight]; })()""")

                # throw: grab with the mouse, then fling right and let go between two frames (a fast PC's quick flick)
                page.mouse.move(*center)
                page.mouse.down()
                page.wait_for_timeout(100)
                page.evaluate("""([x, y]) => {
                    for (let step = 1; step <= 4; step++)
                        dispatchEvent(new PointerEvent("pointermove", { clientX: x + step * 200, clientY: y - step * 20 }));
                    dispatchEvent(new PointerEvent("pointerup", { clientX: x + 800, clientY: y - 80 }));
                }""", center)
                page.mouse.up()
                page.wait_for_timeout(50)
                self.assertEqual(state()["flying"], 1, "a fast release throws it")
                page.wait_for_function("window.creative.holoTools.state.flying === 0", timeout=15000)
                self.assertLess(where()[1], -0.5, "it fell to the bottom edge and rested")

                # particles
                page.evaluate("window.creative.objects[0].rotation.set(0, 0, 0)")  # face on, for the picture
                server.send({"action": "style", "style": "particles"})
                page.wait_for_function("window.creative.holoTools.state.clouds === 1")
                server.send({"action": "implode"})
                page.wait_for_timeout(800)
                if shots:
                    page.screenshot(path=os.path.join(shots, "holo-particles-implode.png"))
                server.send({"action": "restore"})
                page.wait_for_timeout(800)
                if shots:
                    page.screenshot(path=os.path.join(shots, "holo-particles.png"))
                server.send({"action": "style", "style": "wire"})
                page.wait_for_function("window.creative.holoTools.state.clouds === 0")

                # edit: drag a corner handle, pinch the colour wheel
                page.evaluate("window.creative.addShape('cube')")
                server.send({"action": "edit", "on": True})
                page.wait_for_function("window.creative.holoTools.state.edit")
                before = page.evaluate("Array.from(window.creative.focus.children[0].geometry.attributes.position.array.slice(0, 30))")
                handle = page.evaluate("window.creative.holoTools.handles()[7]")
                page.mouse.move(handle["x"], handle["y"])
                page.mouse.down()
                page.mouse.move(handle["x"] + 80, handle["y"] - 60, steps=6)
                page.wait_for_timeout(100)
                page.mouse.up()
                after = page.evaluate("Array.from(window.creative.focus.children[0].geometry.attributes.position.array.slice(0, 30))")
                self.assertNotEqual(before, after, "the corner reshaped the cube")
                wheel = page.evaluate("window.creative.holoTools.wheelCenter()")
                colour_before = page.evaluate("window.creative.focus.children[0].material.color.getHex()")
                page.mouse.move(wheel["x"] + 50, wheel["y"])  # red, fully saturated
                page.mouse.down()
                page.wait_for_timeout(60)
                page.mouse.up()
                colour = page.evaluate("window.creative.focus.children[0].material.color.getHex()")
                self.assertNotEqual(colour, colour_before)
                self.assertGreater(colour >> 16, (colour >> 8) & 0xFF, "a red pick is red")
                if shots:
                    page.mouse.move(640, 700)
                    page.wait_for_timeout(300)
                    page.screenshot(path=os.path.join(shots, "holo-edit.png"))
                server.send({"action": "edit", "on": False})
                page.wait_for_function("!window.creative.holoTools.state.edit")

                # puppetry: record a move, let go, it loops
                server.send({"action": "record"})
                page.wait_for_function("window.creative.holoTools.state.recording")
                cube = page.evaluate("""(() => { const v = window.creative.focus.position.clone(); v.project(window.creative.camera);
                    return [(v.x + 1) / 2 * innerWidth, (1 - v.y) / 2 * innerHeight]; })()""")
                page.mouse.move(*cube)
                page.mouse.down()
                for step in range(30):
                    page.mouse.move(cube[0] + 150 * (step % 15) / 15, cube[1] + (40 if step >= 15 else 0))
                    page.wait_for_timeout(30)
                page.wait_for_timeout(300)  # hold still at the end so the release is not a throw
                page.mouse.up()
                page.wait_for_function("window.creative.holoTools.state.looping === 1")
                seen = {tuple(round(value, 2) for value in page.evaluate(
                    "(() => { const p = window.creative.focus.position; return [p.x, p.y]; })()")) for _ in range(5)
                        if page.wait_for_timeout(150) is None}
                self.assertGreater(len(seen), 1, "it moves along the recorded path")
                server.send({"action": "stop_loop"})
                page.wait_for_function("window.creative.holoTools.state.looping === 0")
                self.assertEqual(errors, [])
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()

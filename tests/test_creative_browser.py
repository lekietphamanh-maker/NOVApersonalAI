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

                # world units per screen pixel at the holograms' depth, so a throw's speed can be set in world units/s
                units_per_px = page.evaluate("""(() => { const c = window.creative.camera, z = 0;
                    const at = (x) => window.creative.objects[0].position.clone().set(x, 0, z).project(c).x * innerWidth / 2;
                    return 1 / (at(1) - at(0)); })()""")

                def fling(start: list[float], dx_units_per_s: float, dy_units_per_s: float, seconds: float = 0.15) -> None:
                    """Grab with the mouse, move at a steady speed for `seconds` and let go while still moving: a throw."""
                    page.mouse.move(*start)
                    page.mouse.down()
                    page.wait_for_timeout(100)
                    page.evaluate("""async ([x, y, vx, vy, seconds]) => {
                        const begin = performance.now();
                        let at = [x, y];
                        while (performance.now() - begin < seconds * 1000) {
                            await new Promise((done) => setTimeout(done, 12));
                            const t = (performance.now() - begin) / 1000;
                            at = [x + vx * t, y + vy * t];
                            dispatchEvent(new PointerEvent("pointermove", { clientX: at[0], clientY: at[1] }));
                        }
                        await new Promise((done) => requestAnimationFrame(done));
                        dispatchEvent(new PointerEvent("pointerup", { clientX: at[0], clientY: at[1] }));
                    }""", [*start, dx_units_per_s / units_per_px, -dy_units_per_s / units_per_px, seconds])
                    page.mouse.up()

                # a gentle throw flies, falls and bounces, and stays
                fling(center, 7, 1)
                self.assertEqual(state()["flying"], 1, "a quick release throws it")
                page.wait_for_function("window.creative.holoTools.state.flying === 0", timeout=15000)
                self.assertEqual(page.evaluate("window.creative.objects.length"), 1, "a gentle throw bounces back")
                self.assertLess(where()[1], -0.5, "it fell to the bottom edge and rested")

                # a hard fling off the left edge deletes it; so does a throw into the bin
                server.send({"action": "add", "shape": "cube"})
                page.wait_for_function("window.creative.objects.length === 2")
                screen_of = """(i) => { const v = window.creative.objects[i].position.clone();
                    v.project(window.creative.camera); return [(v.x + 1) / 2 * innerWidth, (1 - v.y) / 2 * innerHeight]; }"""
                fling(page.evaluate(screen_of, 1), -45, 0, 0.1)
                page.wait_for_function("window.creative.objects.length === 1", timeout=5000)
                bin_box = page.locator("#trash").bounding_box()
                start = page.evaluate(screen_of, 0)
                target = [bin_box["x"] + bin_box["width"] / 2, bin_box["y"] + bin_box["height"] / 2]
                page.mouse.move(*start)
                page.mouse.down()
                page.wait_for_timeout(100)
                page.mouse.move((start[0] + target[0]) / 2, (start[1] + target[1]) / 2, steps=4)
                page.wait_for_timeout(50)
                self.assertGreater(float(page.evaluate("getComputedStyle(trash).getPropertyValue('--open')") or 0), 0,
                                   "the lid lifts as a hologram comes near")
                page.mouse.move(*target, steps=4)
                page.mouse.up()
                page.wait_for_function("window.creative.objects.length === 0", timeout=5000)
                server.send({"action": "add", "shape": "cube"})
                page.wait_for_function("window.creative.objects.length === 1")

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

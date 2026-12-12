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
# The page's first frames are drawn in software: on a busy Windows runner they can starve animation-frame polling, so
# every wait for the page to boot polls on a timer, with the same allowance as the camera start below.
BOOT = {"polling": 500, "timeout": 180000}


def watch_loading(page) -> list[str]:  # noqa: ANN001
    """Console errors, failed requests and error responses. A script that fails to load raises no page error, so
    without these a page that never booted says nothing about why (seen once on the Windows runner)."""
    seen: list[str] = []
    page.on("console", lambda message: seen.append(f"console {message.type}: {message.text}"[:300])
            if message.type == "error" else None)
    page.on("requestfailed", lambda request: seen.append(f"failed {request.url} ({request.failure})"[:300]))
    page.on("response", lambda response: seen.append(f"HTTP {response.status} {response.url}"[:300])
            if response.status >= 400 else None)
    return seen


def wait_for_boot(page, condition: str, errors: list[str], loading: list[str]) -> None:  # noqa: ANN001
    """Wait for the page to boot; if it doesn't, say what it reported instead of only "timeout"."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    try:
        page.wait_for_function(condition, **BOOT)
    except PlaywrightTimeout:
        state = page.evaluate("({ready: document.readyState, creative: Boolean(window.creative)})")
        raise AssertionError(f"the page didn't boot ({condition}): {state}, page errors: {errors}, "
                             f"loading: {[item for item in loading if '/vendor/models/' not in item]}") from None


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
                # Polled on a timer, not on animation frames: a software-drawn first frame can starve rAF polling on a
                # busy Windows runner long enough to time out while the camera is already up.
                slow_start = {"polling": 500, "timeout": 180000}
                page.wait_for_function("window.creative && document.getElementById('camera').videoWidth > 0", **slow_start)
                self.assertTrue(page.locator("#camera-error").is_hidden())
                page.wait_for_function("window.creative.trackingError !== null", **slow_start)
                before = page.evaluate("window.creative.objects.length")
                server.send({"action": "add", "shape": "cube"})
                page.wait_for_function(f"window.creative.objects.length > {before}")
                # Undo takes the last add back; clear wipes everything; one more undo brings the cleared holograms back.
                server.send({"action": "add", "shape": "sphere"})
                page.wait_for_function(f"window.creative.objects.length === {before + 2}")
                server.send({"action": "undo"})
                page.wait_for_function(f"window.creative.objects.length === {before + 1}")
                server.send({"action": "clear"})
                page.wait_for_function("window.creative.objects.length === 0")
                server.send({"action": "undo"})
                page.wait_for_function(f"window.creative.objects.length === {before + 1}")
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
                loading = watch_loading(page)
                page.set_default_timeout(60000)
                page.route("**/vendor/models/**", lambda route: route.abort())
                page.goto(url + "#holo=1")
                wait_for_boot(page, "window.creative && window.creative.holoAr", errors, loading)
                self.assertEqual(page.evaluate("[window.creative.holoAr.anchor, window.creative.holoAr.occlusion]"), ["palm", True])
                self.assertTrue(page.locator("#holo-tip").is_visible())
                self.assertEqual(page.text_content("#anchor"), "Anchor: Palm")
                server.send({"action": "anchor", "target": "object"})
                page.wait_for_function("window.creative.holoAr.anchor === 'object'")
                server.send({"action": "hand_occlusion", "on": False})
                page.wait_for_function("window.creative.holoAr.occlusion === false")
                server.send({"action": "anchor", "target": "off"})
                page.wait_for_function("window.creative.holoAr.anchor === null")
                server.send({"action": "grab_mode", "mode": "scale"})
                server.send({"action": "axis_lock", "on": True})
                page.wait_for_function("window.creative.grabbing.mode === 'scale' && window.creative.grabbing.axisLock")
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_the_pen_writes_casts_a_drawn_circle_and_morphs(self) -> None:
        import math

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
                loading = watch_loading(page)
                page.set_default_timeout(60000)
                page.route("**/vendor/models/**", lambda route: route.abort())
                page.goto(url)
                wait_for_boot(page, "window.creative && window.creative.objects.length === 1", errors, loading)
                pen = lambda: page.evaluate("window.creative.pen")  # noqa: E731

                def draw(points: list[tuple[float, float]]) -> None:
                    page.mouse.move(*points[0])
                    page.mouse.down()
                    for point in points[1:]:
                        page.mouse.move(*point)
                    page.mouse.up()

                server.send({"action": "pen"})
                page.wait_for_function("window.creative.pen.on")
                self.assertIn("on", page.get_attribute("#pen", "class") or "")
                # a circle round (500, 380), started at the right and drawn clockwise
                draw([(500 + 110 * math.cos(i / 40 * math.tau), 380 + 110 * math.sin(i / 40 * math.tau)) for i in range(41)])
                self.assertEqual(pen(), {"on": True, "strokes": 1, "sigil": "circle"}, "it waits for a fist")
                self.assertEqual(page.evaluate("window.creative.objects.length"), 1, "writing grabs nothing")
                page.keyboard.press("Enter")
                self.assertEqual(pen(), {"on": True, "strokes": 0, "sigil": None}, "the drawn circle became the hologram")
                # a sigil casts the family's flat 2D form (circle -> cross-polytope), labelled 2D
                self.assertEqual(page.evaluate(
                    "[window.creative.objects.length, window.creative.objects[1].name, window.creative.objects[1].userData.dimension, window.creative.objects[1].userData.dimLabel]"),
                    [2, "orthoplex", 2, "2D"])
                where = page.evaluate("""(() => { const v = window.creative.objects[1].position.clone();
                    v.project(window.creative.camera); return [(v.x + 1) / 2 * innerWidth, (1 - v.y) / 2 * innerHeight]; })()""")
                self.assertLess(math.dist(where, (500, 380)), 25, "it stands where it was drawn")

                draw([(200 + step * 20, 600) for step in range(15)])  # a line is writing, not a sigil
                self.assertEqual(pen(), {"on": True, "strokes": 1, "sigil": None})
                page.keyboard.press("Backspace")
                self.assertEqual(pen()["strokes"], 0, "Backspace takes the stroke back")
                draw([(200 + step * 20, 600) for step in range(15)])
                server.send({"action": "erase"})
                page.wait_for_function("window.creative.pen.strokes === 0")

                # morph it up the dimensions: four fingers would mean 4D, here done directly
                page.evaluate("window.creative.setDimension(window.creative.objects[1], 4)")
                self.assertEqual(page.evaluate(
                    "[window.creative.objects[1].userData.dimension, window.creative.objects[1].userData.dimLabel]"), [4, "4D"])
                server.send({"action": "pen", "on": False})
                page.wait_for_function("!window.creative.pen.on")
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_holograms_throw_turn_to_particles_reshape_recolour_and_loop(self) -> None:
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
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
                loading = watch_loading(page)
                page.set_default_timeout(60000)
                page.route("**/vendor/models/**", lambda route: route.abort())
                page.goto(url)
                wait_for_boot(page, "window.creative && window.creative.objects.length === 1", errors, loading)
                state = lambda: page.evaluate("window.creative.holoTools.state")  # noqa: E731
                where = lambda: page.evaluate("""(() => { const o = window.creative.objects[0].position;
                    return [o.x, o.y, o.z]; })()""")  # noqa: E731

                # A throw at a known speed, released through the page's own tracker on 60 fps timestamps, so it reads
                # the same however slowly this headless page renders (a few frames a second here).
                release = """([index, vx, vy]) => {
                    const tools = window.creative.holoTools, object = window.creative.objects[index];
                    const pointer = { grab: { object } }, from = object.position.clone();
                    tools.grabbed(pointer, object);
                    const begin = performance.now() / 1000;
                    for (let frame = 1; frame <= 6; frame++) {
                        object.position.set(from.x + vx * frame / 60, from.y + vy * frame / 60, from.z);
                        tools.moved(pointer, object, begin + frame / 60);
                    }
                    tools.released(pointer, pointer.grab, begin + 6 / 60);
                }"""

                # a gentle throw (left, away from the bin) flies, falls and bounces, and stays
                page.evaluate(release, [0, -8, 1])
                self.assertEqual(state()["flying"], 1, "a quick release throws it")
                page.wait_for_function("window.creative.holoTools.state.flying === 0", timeout=15000)
                self.assertEqual(page.evaluate("window.creative.objects.length"), 1, "a gentle throw bounces back")
                self.assertLess(where()[1], -0.5, "it fell to the bottom edge and rested")

                # a hard mouse flick off the left edge deletes it (moves and release between two frames, as a fast
                # PC's quick flick); so does a throw into the bin
                server.send({"action": "add", "shape": "cube"})
                page.wait_for_function("window.creative.objects.length === 2")
                screen_of = """(i) => { const v = window.creative.objects[i].position.clone();
                    v.project(window.creative.camera); return [(v.x + 1) / 2 * innerWidth, (1 - v.y) / 2 * innerHeight]; }"""
                start = page.evaluate(screen_of, 1)
                page.mouse.move(*start)
                page.mouse.down()
                page.wait_for_timeout(100)
                page.evaluate("""([x, y]) => {
                    for (let step = 1; step <= 4; step++)
                        dispatchEvent(new PointerEvent("pointermove", { clientX: x - step * 300, clientY: y }));
                    dispatchEvent(new PointerEvent("pointerup", { clientX: x - 1200, clientY: y }));
                }""", start)
                page.mouse.up()
                page.wait_for_function("window.creative.objects.length === 1", timeout=5000)
                bin_box = page.locator("#trash").bounding_box()
                start = page.evaluate(screen_of, 0)
                target = [bin_box["x"] + bin_box["width"] / 2, bin_box["y"] + bin_box["height"] / 2]
                page.mouse.move(*start)
                page.mouse.down()
                page.wait_for_timeout(100)
                page.mouse.move((start[0] + target[0]) / 2, (start[1] + target[1]) / 2, steps=4)
                # the lid lifts as a hologram comes near
                page.wait_for_function("parseFloat(getComputedStyle(trash).getPropertyValue('--open')) > 0", timeout=3000)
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
                # The loop moves it on drawn frames, which a busy CI runner can stall for a while: wait for the move.
                start = page.evaluate("(() => { const p = window.creative.focus.position; return [p.x, p.y]; })()")
                try:
                    page.wait_for_function("""([x, y]) => { const p = window.creative.focus.position;
                        return Math.abs(p.x - x) > 0.01 || Math.abs(p.y - y) > 0.01; }""", arg=start, timeout=5000)
                except PlaywrightTimeout:
                    self.fail("it moves along the recorded path")
                server.send({"action": "stop_loop"})
                page.wait_for_function("window.creative.holoTools.state.looping === 0")
                self.assertEqual(errors, [])
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()

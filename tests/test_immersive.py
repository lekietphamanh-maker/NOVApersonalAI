import http.client
import json
import math
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import creative_mode  # noqa: E402
import immersive  # noqa: E402


def display(left, top=0, width=1920, height=1080, ppi=96, scale=1.0, primary=False):
    return {"left": left, "top": top, "width": width, "height": height, "ppi": ppi, "scale": scale, "primary": primary}


def close(test, actual, expected, places=6):
    for a, e in zip(actual, expected):
        test.assertAlmostEqual(a, e, places=places)


INCH = 0.0254


class LayoutTests(unittest.TestCase):
    def test_one_screen_is_flat_and_centred_at_its_real_size(self):
        [main] = immersive.screen_layout([display(0, primary=True)])
        width, height = 1920 / 96 * INCH, 1080 / 96 * INCH
        close(self, main["pa"], [-width / 2, -height / 2, 0])
        close(self, main["pb"], [width / 2, -height / 2, 0])
        close(self, main["pc"], [-width / 2, height / 2, 0])
        self.assertTrue(main["primary"])

    def test_a_side_screen_hinges_on_the_main_one_and_turns_in_toward_you(self):
        screens = immersive.screen_layout([display(0, primary=True), display(1920)], {"1": 30})
        main, side = screens
        turn = math.radians(30)  # the frame between the pictures turns with the side monitor
        close(self, [side["pa"][0], side["pa"][2]], [main["pb"][0] + math.cos(turn) * immersive.BEZEL_M, math.sin(turn) * immersive.BEZEL_M])
        width = 1920 / 96 * INCH
        self.assertAlmostEqual(side["pb"][2], math.sin(math.radians(30)) * (width + immersive.BEZEL_M), places=6)
        self.assertGreater(side["pb"][2], 0, "its far edge comes toward you")
        self.assertEqual(side["angle"], 30)

    def test_a_left_screen_mirrors_and_keeps_its_corners_in_order(self):
        left, main = immersive.screen_layout([display(-1920), display(0, primary=True)], {"0": 20})
        self.assertLess(left["pa"][0], left["pb"][0], "lower-left is still on the left")
        self.assertAlmostEqual(left["pb"][0], main["pa"][0] - math.cos(math.radians(20)) * immersive.BEZEL_M, places=6)
        self.assertGreater(left["pa"][2], 0, "the far (left) edge comes toward you")

    def test_a_second_screen_out_continues_the_first_ones_turn(self):
        screens = immersive.screen_layout([display(0, primary=True), display(1920), display(3840)], {"1": 20, "2": 20})
        first, second = screens[1], screens[2]
        close(self, [second["pa"][0], second["pa"][2]],
              [first["pb"][0] + math.cos(math.radians(40)) * immersive.BEZEL_M,
               first["pb"][2] + math.sin(math.radians(40)) * immersive.BEZEL_M])

    def test_a_screen_above_stays_flat_and_sits_over_the_main_one(self):
        main, above = immersive.screen_layout([display(0, primary=True), display(0, top=-1080)])
        self.assertEqual(above["pa"][2], 0)
        self.assertAlmostEqual(above["pa"][1], main["pc"][1], places=6)

    def test_a_scaled_screen_is_measured_by_its_own_pixels_per_inch(self):
        [main] = immersive.screen_layout([display(0, width=3840, height=2160, ppi=144, scale=1.5, primary=True)])
        self.assertAlmostEqual(main["pb"][0] - main["pa"][0], 3840 / 144 * INCH, places=6)

    def test_angles_are_kept_within_reason(self):
        screens = immersive.screen_layout([display(0, primary=True), display(1920)], {"1": 400})
        self.assertEqual(screens[1]["angle"], immersive.MAX_ANGLE)
        screens = immersive.screen_layout([display(0, primary=True), display(1920)], {"1": "nonsense"})
        self.assertEqual(screens[1]["angle"], 0)

    def test_the_webcam_sits_on_top_of_the_main_screen_and_the_eye_rests_in_front(self):
        screens = immersive.screen_layout([display(-1920), display(0, primary=True)])
        main = screens[1]
        camera = immersive.webcam_position(screens)
        self.assertAlmostEqual(camera[0], (main["pa"][0] + main["pb"][0]) / 2)
        self.assertGreater(camera[1], main["pc"][1])
        self.assertGreater(immersive.resting_eye(screens)[2], 0.3)


class WindowPointTests(unittest.TestCase):
    def test_on_windows_a_screen_right_of_a_scaled_main_one_is_found_in_scaled_pixels(self):
        displays = [display(0, width=3840, height=2160, scale=1.5, primary=True), display(3840)]
        with mock.patch.object(immersive.sys, "platform", "win32"):
            x, y = immersive.window_point(displays, 1)
        self.assertGreater(x, 3840 / 1.5, "past the main screen's scaled width")
        self.assertLess(x, 3840 / 1.5 + 1920)
        self.assertEqual(y, 540)

    def test_a_screen_on_the_left_is_at_negative_x(self):
        displays = [display(-1920), display(0, primary=True)]
        with mock.patch.object(immersive.sys, "platform", "win32"):
            x, _ = immersive.window_point(displays, 0)
        self.assertTrue(-1920 < x < 0)

    def test_elsewhere_it_is_the_middle_of_the_rectangle(self):
        with mock.patch.object(immersive.sys, "platform", "darwin"):
            self.assertEqual(immersive.window_point([display(0, primary=True), display(1440, width=1600)], 1), (2240, 540))


class ContentTests(unittest.TestCase):
    def test_the_board_becomes_models_pictures_and_cards(self):
        spec = {"title": "Cart", "parts": [{"name": "deck", "shape": "plate", "size": [1, 0.1, 2], "pos": [0, 0, 0]}]}
        items = [{"id": "a", "kind": "model", "name": "", "text": json.dumps(spec)},
                 {"id": "b", "kind": "picture", "name": "photo", "image": "data:image/png;base64,AAAA", "text": ""},
                 {"id": "c", "kind": "note", "name": "", "text": "x" * 2000},
                 {"id": "d", "kind": "nova", "name": "", "text": "anatomy"},
                 {"id": "e", "kind": "model", "name": "broken", "text": "{not json"},
                 {"id": "f", "kind": "note", "name": "", "text": "   "}]
        scene = immersive.scene_items(items)
        self.assertEqual([item["kind"] for item in scene], ["model", "picture", "card", "card"])
        self.assertEqual(scene[0]["name"], "Cart")
        self.assertEqual(len(scene[2]["text"]), immersive.CARD_TEXT)
        self.assertEqual(scene[3]["name"], "Nova")

    def test_without_a_board_the_last_build_is_shown(self):
        build = {"title": "Rover", "parts": [{"shape": "box"}]}
        self.assertEqual(immersive.scene_items([], build)[0]["spec"], build)
        self.assertEqual(immersive.scene_items([], None), [])
        self.assertEqual(immersive.scene_items([{"id": "x", "kind": "note", "text": "hi"}], build)[0]["kind"], "card")


class ViewTests(unittest.TestCase):
    def make(self, displays, angles=None):
        self.saved = {}
        self.launched = []

        class Process:
            def __init__(self, args): self.args, self.ended = args, False
            def poll(self): return None
            def terminate(self): self.ended = True

        def launch(args):
            process = Process(args)
            self.launched.append(process)
            return process

        return immersive.ImmersiveView(lambda: "http://127.0.0.1:8765/immersive.html", lambda: [],
                                       lambda: dict(angles or self.saved), self.saved.update, lambda: displays, launch)

    def test_one_fullscreen_window_per_monitor_and_only_the_main_one_watches_you(self):
        view = self.make([display(-1920), display(0, primary=True)])
        with mock.patch.object(immersive.app_window, "find_edge", return_value=Path("edge")):
            message = view.start()
        self.assertIn("2 screens", message)
        first, second = (process.args for process in self.launched)
        self.assertIn("--kiosk", first)
        self.assertIn("http://127.0.0.1:8765/immersive.html?screen=0", first)
        self.assertIn("http://127.0.0.1:8765/immersive.html?screen=1&track=1", second)
        self.assertNotIn("--use-fake-ui-for-media-stream", first)
        self.assertIn("--use-fake-ui-for-media-stream", second)
        self.assertNotEqual([a for a in first if a.startswith("--user-data-dir")],
                            [a for a in second if a.startswith("--user-data-dir")], "a profile each: a process each")
        self.assertTrue(view.open)

    def test_closing_ends_the_windows_and_says_so_twice_safely(self):
        view = self.make([display(0, primary=True)])
        with mock.patch.object(immersive.app_window, "find_edge", return_value=Path("edge")):
            view.start()
        with mock.patch.object(immersive.time, "sleep"):
            self.assertEqual(view.stop(), "Immersive view closed.")
            deadline = time.monotonic() + 2
            while not self.launched[0].ended and time.monotonic() < deadline:
                time.sleep(0.01)
        self.assertTrue(self.launched[0].ended)
        self.assertFalse(view.open)
        self.assertIn("isn't open", view.stop())

    def test_no_browser_no_windows(self):
        view = self.make([display(0, primary=True)])
        with mock.patch.object(immersive.app_window, "find_edge", return_value=None):
            self.assertIn("needs Microsoft Edge", view.start())
        self.assertEqual(self.launched, [])

    def test_only_a_real_eye_is_kept_but_any_post_is_a_heartbeat(self):
        view = self.make([display(0, primary=True)])
        self.assertFalse(view.tracking)
        view.set_eye(None)
        self.assertTrue(view.tracking)
        for bad in (["a", 1, 2], [1, 2], [math.nan, 0, 0], "x"):
            view.set_eye(bad)
        self.assertIsNone(view._eye)
        view.set_eye([0.1, 0.2, 0.6])
        self.assertEqual(view._eye, [0.1, 0.2, 0.6])

    def test_turning_a_side_screen_steps_and_stays_in_range(self):
        view = self.make([display(0, primary=True), display(1920)])
        view.turn(1, 1)
        view.turn(1, 1)
        self.assertEqual(self.saved["1"], 10)
        for _ in range(20):
            view.turn(1, 1)
        self.assertEqual(self.saved["1"], immersive.MAX_ANGLE)
        view.turn("x", 1)
        self.assertEqual(set(self.saved), {"1"})
        self.assertEqual(view.scene()["screens"][1]["angle"], immersive.MAX_ANGLE)


class HttpTests(unittest.TestCase):
    """The routes as the pages use them, on the real creative server."""

    @classmethod
    def setUpClass(cls):
        cls.server = creative_mode.CreativeServer()
        cls.view = immersive.ImmersiveView(lambda: "", lambda: [{"kind": "card", "id": "a", "name": "", "text": "hi"}],
                                           lambda: {}, lambda _angles: None, lambda: [display(0, primary=True)])
        cls.server.immersive = cls.view
        cls.server.start()
        cls.port = cls.server._httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def request(self, method, path, body=None, host=None, content_type="application/json"):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Host": host or f"127.0.0.1:{self.port}", "Cookie": f"{creative_mode.KEY_COOKIE}={self.server.key}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers.update({"Content-Type": content_type, "Content-Length": str(len(data))})
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse()
        return response.status, response.read()

    def test_the_scene_has_the_screens_the_webcam_and_the_board(self):
        status, body = self.request("GET", "/immersive/scene")
        self.assertEqual(status, 200)
        scene = json.loads(body)
        self.assertEqual(len(scene["screens"]), 1)
        self.assertEqual(len(scene["webcam"]), 3)
        self.assertEqual(scene["items"][0]["text"], "hi")

    def test_a_rebound_hostname_is_refused(self):
        self.assertEqual(self.request("GET", "/immersive/scene", host="evil.example:80")[0], 403)
        self.assertEqual(self.request("POST", "/immersive/exit", {}, host="evil.example:80")[0], 403)

    def test_without_the_key_nothing_is_read_or_pressed(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/immersive/scene", headers={"Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(connection.getresponse().status, 401)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", "/immersive/exit", body=b"{}", headers={
            "Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json", "Cookie": "nova_creative=guess"})
        self.assertEqual(connection.getresponse().status, 401)

    def test_opening_the_page_with_the_key_hands_over_the_cookie(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", f"/immersive.html?k={self.server.key}&screen=0", headers={"Host": f"127.0.0.1:{self.port}"})
        response = connection.getresponse()
        response.read()
        self.assertIn(f"{creative_mode.KEY_COOKIE}={self.server.key}", response.getheader("Set-Cookie"))
        self.assertIn("SameSite=Strict", response.getheader("Set-Cookie"))

    def test_posts_must_be_json(self):
        self.assertEqual(self.request("POST", "/immersive/eye", {"eye": [0, 0, 1]}, content_type="text/plain")[0], 400)
        self.assertEqual(self.request("POST", "/immersive/nothing", {})[0], 404)

    def test_the_eye_reaches_the_other_screens_through_the_stream(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", "/immersive/stream", headers={"Host": f"127.0.0.1:{self.port}",
                                                                "Cookie": f"{creative_mode.KEY_COOKIE}={self.server.key}"})
        response = connection.getresponse()
        self.assertEqual(response.getheader("Content-Type"), "text/event-stream")
        received = []

        def read():
            line = response.fp.readline()
            while line and not line.startswith(b"data:"):
                line = response.fp.readline()
            received.append(json.loads(line[5:]))

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        deadline = time.monotonic() + 3
        while not self.view._clients and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.request("POST", "/immersive/eye", {"eye": [0.05, 0.1, 0.55]})[0], 204)
        reader.join(3)
        self.assertEqual(received, [{"type": "eye", "eye": [0.05, 0.1, 0.55]}])
        connection.close()


if __name__ == "__main__":
    unittest.main()

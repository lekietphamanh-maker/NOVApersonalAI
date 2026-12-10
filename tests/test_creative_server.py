"""Creative mode's server: the control orb's presses and the objects the camera sees reach Nova; other pages can't."""
import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import creative_mode


class CreativeServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = creative_mode.CreativeServer()
        self.pressed: list[str] = []
        self.server.on_control = self.pressed.append
        self.base = self.server.start().rsplit("/", 1)[0]
        self.key = {"Cookie": f"{creative_mode.KEY_COOKIE}={self.server.key}"}

    def tearDown(self) -> None:
        self.server.stop()

    def post(self, path: str, body: object, content_type: str = "application/json") -> int:
        request = Request(self.base + path, data=json.dumps(body).encode(), headers={"Content-Type": content_type, **self.key}, method="POST")
        try:
            with urlopen(request, timeout=5) as response:
                return response.status
        except HTTPError as error:
            return error.code

    def test_close_tool_turns_the_camera_off_like_the_exit_button(self) -> None:
        reply = creative_mode.run_tool(self.server, {"action": "close"})
        self.assertEqual(self.pressed, ["exit"])
        self.assertIn("camera is off", reply)

    def test_controls_reach_nova(self) -> None:
        self.assertEqual(self.post("/control", {"action": "volume_up"}), 204)
        self.assertEqual(self.post("/control", {"action": "exit"}), 204)
        self.assertEqual(self.pressed, ["volume_up", "exit"])

    def test_unknown_actions_and_form_posts_are_refused(self) -> None:
        self.assertEqual(self.post("/control", {"action": "shutdown"}), 400)
        # What a page on another site could send without a CORS preflight:
        self.assertEqual(self.post("/control", {"action": "volume_up"}, "text/plain"), 400)
        self.assertEqual(self.pressed, [])

    def test_what_the_camera_sees(self) -> None:
        self.assertIn("closed", self.server.seen())  # no page is open
        with urlopen(Request(self.base + "/commands", headers=self.key), timeout=5):
            pass  # the page polls: creative mode is open
        self.assertEqual(self.post("/seen", ["cup (held)", "cell phone"]), 204)
        self.assertIn("cup (held), cell phone", creative_mode.run_tool(self.server, {"action": "look"}))
        self.assertEqual(self.post("/seen", []), 204)
        self.assertIn("nothing it knows", self.server.seen())
        self.assertIn("No vision model", self.server.seen())

    def test_a_vision_model_names_what_you_show(self) -> None:
        import base64
        import threading
        with urlopen(Request(self.base + "/commands", headers=self.key), timeout=5):
            pass
        photo = b"\xff\xd8\xff\xe0 a tiny jpeg"
        named = []
        self.server.identify = lambda jpeg, guess: named.append((jpeg, guess)) or "red Rubik's cube"

        def page_answers() -> None:  # the page sees the snapshot command and posts a photo
            for _ in range(50):
                with urlopen(Request(self.base + "/commands", headers=self.key), timeout=5) as response:
                    if any(command["action"] == "snapshot" for command in json.loads(response.read())):
                        self.post("/snapshot", {"image": "data:image/jpeg;base64," + base64.b64encode(photo).decode(), "guess": "cup"})
                        return
                threading.Event().wait(0.05)
        threading.Thread(target=page_answers, daemon=True).start()
        self.assertIn("red Rubik's cube", self.server.seen())
        self.assertEqual(named, [(photo, "cup")])
        # The orb's button: the photo goes straight to Nova; not-a-JPEG is refused.
        scans = []
        self.server.on_scan = lambda jpeg, guess: scans.append(guess)
        self.assertEqual(self.post("/snapshot", {"image": base64.b64encode(photo).decode(), "guess": "", "ask": True}), 204)
        self.assertEqual(self.post("/snapshot", {"image": base64.b64encode(b"not a jpeg").decode(), "ask": True}), 400)
        self.assertEqual(scans, [""])



def small_jpeg(color: tuple[int, int, int]) -> bytes:
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 36), color).save(out, "JPEG")
    return out.getvalue()


class PhotoTests(unittest.TestCase):
    """The photo booth: photos are saved whole on this PC, blended into the average, and taken on request."""

    def setUp(self) -> None:
        import tempfile
        from pathlib import Path
        self.server = creative_mode.CreativeServer()
        self.folder = Path(tempfile.mkdtemp()) / "Nova"
        self.server.photo_folder = self.folder
        self.saved: list = []
        self.server.on_photo = self.saved.append
        self.base = self.server.start().rsplit("/", 1)[0]
        self.key = {"Cookie": f"{creative_mode.KEY_COOKIE}={self.server.key}"}

    def tearDown(self) -> None:
        self.server.stop()

    def post_photo(self, jpeg: bytes) -> tuple[int, dict]:
        import base64
        body = json.dumps({"image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(), "lens": "pixel"}).encode()
        request = Request(self.base + "/photo", data=body, headers={"Content-Type": "application/json", **self.key}, method="POST")
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, {}

    def test_photos_are_saved_and_piled_into_the_average(self) -> None:
        from PIL import Image
        status, answer = self.post_photo(small_jpeg((255, 0, 0)))
        self.assertEqual(status, 200)
        self.assertTrue((self.folder / answer["saved"]).is_file())
        self.assertEqual(self.post_photo(small_jpeg((0, 0, 255)))[0], 200)
        photos = sorted(path.name for path in self.folder.glob("nova-*.jpg"))
        self.assertEqual(len(photos), 2, photos)  # two in the same second get different names
        self.assertEqual(json.loads((self.folder / "average.json").read_text())["count"], 2)
        red, _green, blue = Image.open(self.folder / "average.jpg").convert("RGB").getpixel((480, 270))
        self.assertTrue(100 < red < 160 and 100 < blue < 160, (red, blue))  # half red, half blue
        self.assertEqual(list(self.folder.glob("*.part")), [])  # nothing half-written left behind
        self.assertEqual(sorted(path.name for path in self.saved), photos)  # Nova heard about both
        self.assertEqual(self.post_photo(b"not a jpeg")[0], 400)

    def test_take_a_photo_lens_and_kiss_cam_on_request(self) -> None:
        import threading
        with urlopen(Request(self.base + "/commands", headers=self.key), timeout=5):
            pass  # the page polls: creative mode is open
        seen: list = []

        done = threading.Event()
        self.addCleanup(done.set)

        def page() -> None:  # the open page: does what Nova asks; a photo after its countdown
            while not done.wait(0.05):
                try:
                    with urlopen(Request(self.base + "/commands", headers=self.key), timeout=5) as response:
                        commands = json.loads(response.read())
                except OSError:
                    return  # the test is over
                for command in commands:
                    seen.append(command)
                    if command["action"] == "photo":
                        self.post_photo(small_jpeg((20, 200, 20)))
        threading.Thread(target=page, daemon=True).start()
        self.server.describe = lambda jpeg: "two friends laughing in a bright kitchen"
        result = creative_mode.run_tool(self.server, {"action": "photo", "describe": True})
        self.assertIn("saved it as nova-", result)
        self.assertIn("two friends laughing", result)
        self.assertIn("Camera lens: ascii", creative_mode.run_tool(self.server, {"action": "lens", "lens": "ascii"}))
        self.assertIn("Unknown lens", creative_mode.run_tool(self.server, {"action": "lens", "lens": "sepia"}))
        self.assertIn("Kiss cam is on", creative_mode.run_tool(self.server, {"action": "kiss_cam"}))
        self.assertIn("Kiss cam is off", creative_mode.run_tool(self.server, {"action": "kiss_cam", "on": False}))
        self.assertIn("open palm", creative_mode.run_tool(self.server, {"action": "anchor", "target": "palm"}))
        self.assertIn("Unknown anchor", creative_mode.run_tool(self.server, {"action": "anchor", "target": "shoulder"}))
        self.assertIn("hides the holograms", creative_mode.run_tool(self.server, {"action": "hand_occlusion"}))
        self.assertIn("Spun", creative_mode.run_tool(self.server, {"action": "spin"}))
        self.assertIn("clouds of light", creative_mode.run_tool(self.server, {"action": "style", "style": "particles"}))
        self.assertIn("corner handle", creative_mode.run_tool(self.server, {"action": "edit"}))
        self.assertIn("Recording", creative_mode.run_tool(self.server, {"action": "record"}))
        self.assertIn("knot", creative_mode.run_tool(self.server, {"action": "implode"}))
        self.assertIn("turns a hologram", creative_mode.run_tool(self.server, {"action": "grab_mode", "mode": "rotate"}))
        self.assertIn("Unknown grab mode", creative_mode.run_tool(self.server, {"action": "grab_mode", "mode": "fling"}))
        self.assertIn("Axis lock is on", creative_mode.run_tool(self.server, {"action": "axis_lock"}))
        threading.Event().wait(0.4)
        self.assertEqual([command for command in seen if command["action"] != "photo"],
                         [{"action": "lens", "lens": "ascii"}, {"action": "kiss_cam", "on": True}, {"action": "kiss_cam", "on": False},
                          {"action": "anchor", "target": "palm"}, {"action": "hand_occlusion", "on": True}, {"action": "spin"},
                          {"action": "style", "style": "particles"}, {"action": "edit", "on": True}, {"action": "record"},
                          {"action": "implode"}, {"action": "grab_mode", "mode": "rotate"}, {"action": "axis_lock", "on": True}])


class OpenWindowTests(unittest.TestCase):
    """Creative mode shows inside Nova's window when it can, else in an app window of its own, and the hand_music
    switch reaches the page (opening it first when it is closed)."""

    def setUp(self) -> None:
        from unittest import mock
        self.server = creative_mode.CreativeServer()
        self.addCleanup(self.server.stop)
        self.launched: list[tuple] = []
        patch = mock.patch.object(creative_mode.app_window, "open_window",
                                  side_effect=lambda url, profile, title: self.launched.append((url, profile, title)))
        patch.start()
        self.addCleanup(patch.stop)

    def test_inside_novas_window_when_it_is_open(self) -> None:
        shown: list[str] = []
        self.server.open_in_app = lambda url: shown.append(url) or True
        url = self.server.open_window()
        self.assertEqual(shown, [url])
        self.assertEqual(self.launched, [])

    def test_else_an_app_window_with_novas_own_profile(self) -> None:
        url = self.server.open_window()
        self.assertEqual(len(self.launched), 1)
        launched_url, profile, title = self.launched[0]
        self.assertEqual(launched_url, url)
        self.assertEqual(profile.name, "creative-browser")
        self.assertEqual(title, "Nova · Iris")  # creative/index.html's <title>, so the window is lifted

    def test_hand_music_opens_creative_mode_and_turns_on(self) -> None:
        reply = creative_mode.run_tool(self.server, {"action": "hand_music"})
        self.assertIn("Hand music is on", reply)
        self.assertEqual(len(self.launched), 1)  # creative mode was closed: it opens first
        self.assertEqual(creative_mode.run_tool(self.server, {"action": "hand_music", "on": False}), "Hand music is off.")
        self.assertEqual(len(self.launched), 1)  # turning it off never opens a window
        self.assertEqual(self.server.take_commands(), [{"action": "hand_music", "on": True}, {"action": "hand_music", "on": False}])


if __name__ == "__main__":
    unittest.main()


class CreativeServerPortTests(unittest.TestCase):
    def test_a_stopped_server_lets_go_of_its_port_and_two_live_ones_never_share_one(self) -> None:
        import socket

        first = creative_mode.CreativeServer()
        first.start()
        second = creative_mode.CreativeServer()
        second.start()
        self.addCleanup(second.stop)
        self.assertNotEqual(first.port, second.port, "a second server bound the port beside the first")
        port = first.port
        still_referenced = first._httpd  # as a browser's keep-alive connection keeps its handler thread, and the server
        first.stop()
        # A socket left open after stop keeps accepting into its backlog: the next page's requests would hang there.
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=2).close()
        del still_referenced

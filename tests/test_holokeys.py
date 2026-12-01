"""HoloKeys: what a tap may do is decided here, not by the page; settings fall back to defaults; the bridge serves the
page, its settings and its taps only to a paired device."""
from __future__ import annotations

import http.client
import json
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import holokeys
import phone_bridge


class PlanTests(unittest.TestCase):
    def test_letters_keys_and_wedges_become_steps(self) -> None:
        saved = {"dial": {"SIN": "type:sin(", "RH": "pc:volume_up"}}
        steps = holokeys.plan([{"t": "text", "v": "hi"}, {"t": "key", "v": "enter"}, {"t": "segment", "v": "SIN"},
                               {"t": "segment", "v": "RH"}, {"t": "segment", "v": "ESC"}], saved)
        # ESC is a pop-up wedge by default: the page opens its panel, nothing happens on the PC
        self.assertEqual(steps, [("text", "hi"), ("key", "enter"), ("text", "sin("), ("pc", "volume_up")])

    def test_panel_buttons_and_settings_stay_on_the_list(self) -> None:
        taps = [{"t": "pc", "v": "mic"}, {"t": "key", "v": "word"}, {"t": "setting", "v": "theme:red"},
                {"t": "setting", "v": "theme:plaid"}, {"t": "setting", "v": "quote:off"}, {"t": "setting", "v": "volume:11"}]
        self.assertEqual(holokeys.plan(taps, None), [("pc", "mic"), ("key", "word"), ("setting", "theme:red"),
                                                     ("setting", "quote:off")])

    def test_the_page_cannot_ask_for_anything_off_the_list(self) -> None:
        bad = [{"t": "pc", "v": "format_c"}, {"t": "key", "v": "alt+f4"}, {"t": "segment", "v": "NOPE"}, "x",
               {"t": "text", "v": ""}, {"t": "shell", "v": "calc"}]
        self.assertEqual(holokeys.plan(bad, None), [])
        self.assertEqual(holokeys.plan("not a list", None), [])
        self.assertEqual(len(holokeys.plan([{"t": "text", "v": "a"}] * 500, None)), holokeys.MAX_EVENTS)
        self.assertEqual(holokeys.plan([{"t": "text", "v": "x" * 999}], None), [("text", "x" * holokeys.MAX_TEXT)])

    def test_the_owners_wedge_choices_win_and_bad_ones_fall_back(self) -> None:
        saved = {"dial": {"SIN": "pc:mute", "COS": "pc:rm -rf"}, "theme": "plaid", "legends": "letters"}
        current = holokeys.settings(saved)
        self.assertEqual((current["dial"]["SIN"], current["dial"]["COS"]), ("pc:mute", "widget:math"))
        self.assertEqual((current["theme"], current["legends"]), ("glass", "letters"))
        self.assertEqual(holokeys.plan([{"t": "segment", "v": "SIN"}], saved), [("pc", "mute")])
        self.assertEqual(set(current["dial"]), set(holokeys.SEGMENTS))

    def test_every_wedge_has_a_default_and_every_default_is_a_choice(self) -> None:
        self.assertEqual(set(holokeys.DEFAULT_DIAL), set(holokeys.SEGMENTS))
        self.assertTrue(set(holokeys.DEFAULT_DIAL.values()) <= set(holokeys.CHOICES))
        config = holokeys.page_config(None)
        self.assertEqual(config["titles"]["SAVE"], "Pop-up: Nova (mic, brain, stop, send)")
        self.assertEqual(config["dial"]["CLOSE"], "page:dial_only")
        self.assertIn("FILE MANAGEMENT", config["captions"])


class BridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.mkdtemp()
        patcher = mock.patch.dict("os.environ", {"ALFRED_DATA_DIR": folder, "LOCALAPPDATA": folder})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.taps: list = []
        self.bridge = phone_bridge.PhoneBridge(ask=lambda text, approve: "", control=lambda action: "",
                                               holokeys=lambda events: self.taps.append(events) or "",
                                               holokeys_settings=lambda: {"theme": "red"},
                                               holokeys_live=lambda: {"music": {"title": "Midnight City", "playing": True}})
        self.bridge.start(host="127.0.0.1", port=0, setup_port=0)
        self.addCleanup(self.bridge.stop)
        self.port = self.bridge._httpd.server_address[1]

    def call(self, method: str, path: str, body: object = None, token: str | None = None) -> tuple[int, bytes]:
        connection = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=10, context=ssl._create_unverified_context())
        headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
        connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
        response = connection.getresponse()
        return response.status, response.read()

    def test_the_page_is_served_and_only_a_paired_device_can_type(self) -> None:
        status, page = self.call("GET", "/holokeys")
        self.assertEqual(status, 200)
        self.assertIn(b"HoloKeys", page)
        self.assertEqual(self.call("POST", "/api/holokeys", {"events": [{"t": "text", "v": "a"}]})[0], 401)
        self.assertEqual(self.call("GET", "/api/holokeys")[0], 401)
        self.assertEqual(self.taps, [])
        status, body = self.call("GET", "/api/holokeys?latency=14", token=self.bridge.token)
        self.assertEqual((status, json.loads(body)["theme"]), (200, "red"))
        self.assertEqual(json.loads(body)["live"]["music"]["title"], "Midnight City")  # what the Media panel shows
        self.assertEqual(self.bridge.holokeys_seen["latency"], 14)
        self.assertEqual(self.call("POST", "/api/holokeys", {"events": [{"t": "text", "v": "a"}]}, self.bridge.token)[0], 200)
        self.assertEqual(self.taps, [[{"t": "text", "v": "a"}]])
        self.assertIn("/holokeys#token=", self.bridge.holokeys_url())


if __name__ == "__main__":
    unittest.main()

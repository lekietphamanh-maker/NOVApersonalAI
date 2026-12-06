"""Geo's photo locator: the photo is cleaned (EXIF and GPS stripped, the owner warned), people and plates never count as
evidence, the code decides how sure the answer is (under 250 m needs two kinds of evidence), Claude looks only after
a yes, the result names the place and goes into Geo's notebook, and Telegram photos and the spoken question reach it."""
from __future__ import annotations

import io
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

from PIL import Image

import geolocate
import instant_commands
import telegram_remote
from geo_actions import NO_PHOTO, GeoActions


def photo_bytes(fmt: str = "JPEG", gps: bool = False) -> bytes:
    image = Image.new("RGB", (64, 48), (120, 160, 200))
    out = io.BytesIO()
    if gps:
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"
        exif.get_ifd(geolocate.GPS_IFD).update({1: "N", 2: (40.0, 26.0, 46.0), 3: "W", 4: (79.0, 58.0, 56.0)})
        image.save(out, fmt, exif=exif)
    else:
        image.save(out, fmt)
    return out.getvalue()


def answer(*kinds: str, radius: float = 0.1, **extra: Any) -> dict[str, Any]:
    return {"evidence": [{"kind": kind, "clue": f"clue {index}", "suggests": "somewhere"} for index, kind in enumerate(kinds)],
            "place": "Pittsburgh", "lat": 40.4406, "lon": -79.9959, "radius_km": radius, **extra}


class PrepareTests(unittest.TestCase):
    def test_gps_is_found_then_stripped_with_every_other_exif_detail(self) -> None:
        photo = geolocate.prepare(photo_bytes(gps=True))
        self.assertTrue(photo.had_gps)
        cleaned = Image.open(io.BytesIO(photo.jpeg))
        self.assertEqual(dict(cleaned.getexif()), {}, "no camera details and no GPS go anywhere")
        self.assertFalse(geolocate.prepare(photo_bytes()).had_gps)

    def test_jpg_png_and_webp_only(self) -> None:
        for fmt, name in (("JPEG", "JPG"), ("PNG", "PNG"), ("WEBP", "WEBP")):
            self.assertEqual(geolocate.prepare(photo_bytes(fmt)).format, name)
        with self.assertRaisesRegex(ValueError, "JPG, PNG and WEBP"):
            geolocate.prepare(photo_bytes("GIF"))
        with self.assertRaisesRegex(ValueError, "can open"):
            geolocate.prepare(b"not a picture at all")
        with self.assertRaises(ValueError):
            geolocate.from_data_url("data:image/png;base64,***")

    def test_a_big_photo_is_shrunk_for_the_models(self) -> None:
        out = io.BytesIO()
        Image.new("RGB", (4000, 3000)).save(out, "JPEG")
        self.assertEqual(max(Image.open(io.BytesIO(geolocate.prepare(out.getvalue()).jpeg)).size), geolocate.LONGEST_SIDE)


class JudgeTests(unittest.TestCase):
    def test_under_250_m_needs_two_kinds_of_evidence(self) -> None:
        lone = geolocate.judge(answer("landmark", "landmark", radius=0.05))
        self.assertEqual((lone.tier, lone.radius_km, lone.widened), ("nearby", geolocate.WIDENED_KM, True))
        pair = geolocate.judge(answer("landmark", "text", radius=0.05))
        self.assertEqual((pair.tier, pair.radius_km, pair.widened), ("exact", 0.05, False))

    def test_tiers_follow_the_radius(self) -> None:
        self.assertEqual(geolocate.judge(answer("terrain", radius=4)).tier, "nearby")
        self.assertEqual(geolocate.judge(answer("terrain", radius=300)).tier, "area")
        self.assertEqual(geolocate.judge(answer("terrain", radius=5000)).tier, "unknown")

    def test_people_and_plates_are_never_evidence(self) -> None:
        located = geolocate.judge({**answer(), "evidence": [
            {"kind": "landmark", "clue": "a woman's face in front", "suggests": "Asia"},
            {"kind": "text", "clue": "the car's licence plate reads ABC 123", "suggests": "Ontario"},
            {"kind": "faces", "clue": "a crowd", "suggests": "a city"},
            {"kind": "architecture", "clue": "brick row houses", "suggests": "the US north-east"}]})
        self.assertEqual([item.kind for item in located.evidence], ["architecture"])
        self.assertEqual(located.dropped, 3)

    def test_no_evidence_or_no_coordinates_is_unknown(self) -> None:
        self.assertEqual(geolocate.judge({**answer(), "evidence": []}).tier, "unknown")
        self.assertEqual(geolocate.judge({**answer("terrain"), "lat": None}).tier, "unknown")
        self.assertEqual(geolocate.judge({**answer("terrain"), "lat": 123}).tier, "unknown")
        self.assertEqual(geolocate.judge({}).tier, "unknown")

    def test_the_answer_is_found_inside_prose(self) -> None:
        self.assertEqual(geolocate.parse_answer('Sure: ```json\n{"lat": 1, "lon": 2}\n```')["lon"], 2)
        self.assertEqual(geolocate.parse_answer("no json here"), {})

    def test_the_place_is_named_as_finely_as_the_tier_allows(self) -> None:
        asked: list[str] = []
        located = geolocate.judge(answer("landmark", "text", radius=0.05))
        name = geolocate.name_place(located, lambda url: asked.append(url) or
                                    {"display_name": "PPG Place, Market Square, Downtown, Pittsburgh, Allegheny County, USA"})
        self.assertEqual(name, "PPG Place, Market Square, Downtown, Pittsburgh")
        self.assertIn("zoom=18", asked[0])
        self.assertEqual(geolocate.name_place(geolocate.judge({})), "")

    def test_what_geo_says_and_keeps(self) -> None:
        from dataclasses import replace
        located = replace(geolocate.judge(answer("landmark", "text", radius=0.05)), place="PPG Place, Pittsburgh")
        self.assertIn("within about 50 metres", geolocate.spoken(located))
        self.assertIn("PPG Place", geolocate.history_line(located))
        self.assertIn("can't tell", geolocate.spoken(geolocate.judge({})))


class FakeUi:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def emit(self, event: dict[str, Any]) -> None:
        self.events.append(event)


class FakeApp(GeoActions):
    def __init__(self, vision: str | None, claude_answer: dict[str, Any] | None, private: str = "normal") -> None:
        self.ui = FakeUi()
        self.state = {"model": {"vision": vision}}
        self.agent = type("Agent", (), {"base_url": "http://ollama", "priming": type("P", (), {"vault": Path(tempfile.mkdtemp())})()})()
        self.claude_answer, self.private = claude_answer, private
        self._locating = threading.Lock()
        self._held_photo = None

    def _private_topics(self) -> str:
        return self.private

    def _claude_looker(self):  # type: ignore[override]
        if self.claude_answer is None or self.private == "personal":
            return None
        return lambda _image, _question: __import__("json").dumps(self.claude_answer)


class LocateFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.local = answer("vegetation", radius=600)
        self._ask_local, self._name = geolocate.ask_local, geolocate.name_place
        geolocate.ask_local = lambda *_args, **_kw: self.local
        geolocate.name_place = lambda located, *_args: "Pittsburgh, Pennsylvania" if located.lat is not None else ""

    def tearDown(self) -> None:
        geolocate.ask_local, geolocate.name_place = self._ask_local, self._name

    def test_no_photo_opens_the_locate_panel(self) -> None:
        app = FakeApp("qwen2.5vl:3b", None)
        self.assertEqual(app.locate_photo(lambda *_: True), NO_PHOTO)
        self.assertEqual(app.ui.events[-1], {"type": "room_open", "id": "world", "satellite": "locate"})

    def test_claude_looks_only_after_a_yes(self) -> None:
        asked: list[dict[str, Any]] = []
        app = FakeApp("qwen2.5vl:3b", answer("landmark", "text", radius=0.1))
        app._hold_photo(photo_bytes(gps=True), "panel")
        said = app.locate_photo(lambda name, arguments: asked.append(arguments) or False)
        self.assertEqual(len(asked), 1)
        self.assertIn("Should I send the photo to Claude", asked[0]["speak"])
        self.assertIn("Roughly", said, "declined: the local answer stands")
        self.assertIn("GPS", said, "the owner hears the photo carried GPS")
        said = app.locate_photo(lambda *_: True)
        done = [event for event in app.ui.events if event.get("stage") == "done"][-1]
        self.assertEqual((done["result"]["tier"], done["result"]["brain"]), ("exact", "Claude (online)"))
        self.assertIn("Pinned", said)
        notebook = next(Path(app.agent.priming.vault, "rooms").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("Located a photo: Pittsburgh", notebook)
        self.assertNotIn("base64", notebook)

    def test_a_good_local_answer_or_the_privacy_setting_keeps_it_on_this_pc(self) -> None:
        self.local = answer("landmark", "text", radius=2)
        app = FakeApp("qwen2.5vl:3b", answer("landmark", "text", radius=0.1))
        app._hold_photo(photo_bytes(), "panel")
        app.locate_photo(lambda *_: self.fail("nothing to ask: the local answer is nearby"))
        self.local = answer("vegetation", radius=600)
        private = FakeApp("qwen2.5vl:3b", answer("landmark", "text", radius=0.1), private="personal")
        private._hold_photo(photo_bytes(), "panel")
        private.locate_photo(lambda *_: self.fail("personal: never offered to Claude"))

    def test_without_any_eyes_geo_says_what_to_get(self) -> None:
        app = FakeApp(None, None)
        app._hold_photo(photo_bytes(), "panel")
        self.assertIn("vision model", app.locate_photo(lambda *_: True))


class EntryPointTests(unittest.TestCase):
    def test_the_spoken_question(self) -> None:
        for said in ("Geo, where was this taken?", "where was this photo taken", "locate this picture",
                     "hey nova where is this picture from"):
            self.assertEqual(instant_commands.match(said).tool, "locate_photo", said)
        self.assertIsNone(instant_commands.match("where is this"))
        self.assertEqual(instant_commands.match("Geo locate").arguments, {"id": "world", "satellite": "locate"})

    def test_telegram_photos_and_image_files_are_picked_up(self) -> None:
        self.assertEqual(telegram_remote._photo_file({"photo": [{"file_id": "small", "file_size": 10},
                                                                {"file_id": "big", "file_size": 900}]}), "big")
        self.assertEqual(telegram_remote._photo_file({"document": {"file_id": "doc", "mime_type": "image/webp"}}), "doc")
        self.assertEqual(telegram_remote._photo_file({"document": {"file_id": "x", "mime_type": "application/pdf"}}), "")
        self.assertEqual(telegram_remote._photo_file({"text": "hi"}), "")

    def test_a_telegram_photo_is_handed_over_and_a_caption_is_answered(self) -> None:
        remote = telegram_remote.TelegramRemote.__new__(telegram_remote.TelegramRemote)
        sent: list[str] = []
        answered: list[str] = []
        remote.bot = type("Bot", (), {"download": lambda _self, file_id: f"bytes of {file_id}".encode()})()
        remote.on_photo = lambda data: f"held {data.decode()}"
        remote.send = lambda _chat, text: sent.append(text)
        remote._answer = lambda _chat, text: answered.append(text)
        remote._photo(1, {"photo": [{"file_id": "big", "file_size": 9}]}, "")
        remote._photo(1, {"photo": [{"file_id": "big", "file_size": 9}]}, "where was this taken?")
        self.assertEqual((sent, answered), (["held bytes of big"], ["where was this taken?"]))


if __name__ == "__main__":
    unittest.main()

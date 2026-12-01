"""The satellite map: tiles (offline area first, Esri only in memory), the Wilmington download, God's Eye's feeds,
the companion apps (download, settings, compose, Shadowbroker's signed channel) and the tile route's token."""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import companion_apps
import gods_eye
import satellite_tiles
from ui_server import UiServer


def store(fetch=None) -> satellite_tiles.TileStore:
    return satellite_tiles.TileStore(Path(tempfile.mkdtemp()), fetch or (lambda url: b"JPEG:" + url.encode()))


class TileTests(unittest.TestCase):
    def test_a_kept_area_wins_and_works_with_no_internet(self) -> None:
        def offline(_url: str) -> bytes:
            raise OSError("no internet")
        tiles = store(offline)
        tiles.pack("wilmington-nc").put(14, 4547, 6527, b"kept photo")
        self.assertEqual(tiles.get("imagery", 14, 4547, 6527), (b"kept photo", "image/jpeg"))
        self.assertIsNone(tiles.get("imagery", 14, 1, 1))  # not kept, Esri and USGS both out of reach

    def test_esri_stays_in_memory_and_public_tiles_go_on_disk(self) -> None:
        asked: list[str] = []
        tiles = store(lambda url: asked.append(url) or b"tile")
        tiles.get("imagery", 3, 2, 1)
        tiles.get("imagery", 3, 2, 1)
        tiles.get("usgs", 3, 2, 1)
        tiles.get("usgs", 3, 2, 1)
        self.assertEqual(len(asked), 2)  # each fetched once
        self.assertIn("World_Imagery/MapServer/tile/3/1/2", asked[0])  # Esri's order is z/y/x
        on_disk = [path.name for path in (tiles.folder / "cache").rglob("*.*")]
        self.assertEqual(on_disk, ["1.jpg"])  # only USGS's tile

    def test_the_nasa_day_is_clamped_and_bad_requests_get_nothing(self) -> None:
        asked: list[str] = []
        tiles = store(lambda url: asked.append(url) or b"tile")
        tiles.get("daily", 2, 1, 1, day="1999-01-01")
        self.assertNotIn("1999-01-01", asked[0])
        self.assertIsNone(tiles.get("daily", 12, 1, 1))     # NASA's picture stops at zoom 9
        self.assertIsNone(tiles.get("nothing", 1, 0, 0))
        self.assertIsNone(tiles.get("imagery", 2, 9, 0))    # x past the edge
        self.assertEqual(satellite_tiles.parse_tile_path("/tiles/imagery/12/1100/1600"), ("imagery", 12, 1100, 1600))
        self.assertIsNone(satellite_tiles.parse_tile_path("/tiles/../etc/1/1/1"))

    def test_the_wilmington_download_resumes_and_skips_zooms_usgs_lacks(self) -> None:
        small = satellite_tiles.Pack("tiny", "Tiny", (satellite_tiles.Area(-77.95, 34.20, -77.94, 34.21, 14, 16),), (-77.9, 34.2), "")
        calls: list[str] = []

        def fetch(url: str) -> bytes:
            calls.append(url)
            if "/tile/16/" in url:
                raise HTTPError(url, 404, "no photo", {}, None)
            return b"photo"
        original = dict(satellite_tiles.PACKS)
        satellite_tiles.PACKS["tiny"] = small
        satellite_tiles.MISSING_ZOOM, before = 2, satellite_tiles.MISSING_ZOOM
        satellite_tiles.PACK_PAUSE, pause = 0, satellite_tiles.PACK_PAUSE
        try:
            tiles = store(fetch)
            tiles.download_pack("tiny", lambda: None, threading.Event())
            kept = tiles.pack("tiny").count()
            at_16 = sum("/tile/16/" in url for url in calls)
            self.assertEqual(at_16, 2)  # gave up on zoom 16 after two misses
            self.assertGreater(kept, 0)
            calls.clear()
            tiles.download_pack("tiny", lambda: None, threading.Event())  # again: only what's missing
            self.assertTrue(all("/tile/16/" in url for url in calls))
            self.assertFalse(tiles.jobs["tiny"]["running"])
        finally:
            satellite_tiles.PACKS.clear()
            satellite_tiles.PACKS.update(original)
            satellite_tiles.MISSING_ZOOM, satellite_tiles.PACK_PAUSE = before, pause

    def test_the_real_wilmington_area_is_about_a_gigabyte(self) -> None:
        pack = satellite_tiles.PACKS["wilmington-nc"]
        self.assertTrue(30_000 < satellite_tiles.pack_size(pack) < 80_000)

    def test_tiles_need_the_token(self) -> None:
        server = UiServer(lambda name, args: None, lambda: {})
        server.on_tile = lambda path, day: (b"img", "image/png") if path == "/tiles/imagery/1/0/0" else None
        url = server.start(port=0).split("/#")[0]
        try:
            with self.assertRaises(HTTPError) as refused:
                urlopen(f"{url}/tiles/imagery/1/0/0?t=wrong", timeout=5)
            self.assertEqual(refused.exception.code, 401)
            with urlopen(f"{url}/tiles/imagery/1/0/0?t={server.token}", timeout=5) as answer:
                self.assertEqual((answer.read(), answer.headers["Content-Type"]), (b"img", "image/png"))
        finally:
            server.stop()


class GodsEyeTests(unittest.TestCase):
    def test_flights_skip_the_ground_and_flag_military(self) -> None:
        feed = {"ac": [{"hex": "abc123", "flight": "AAL12 ", "lat": 34.2, "lon": -77.9, "alt_baro": 32000, "gs": 450,
                        "track": 90, "dbFlags": 1}, {"hex": "def", "lat": 34.1, "lon": -77.8, "alt_baro": "ground"},
                       {"hex": "nolat"}]}
        found = gods_eye.flights(34.2, -77.9, 900, fetch=lambda url: json.dumps(feed).encode())
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["call"], found[0]["military"], found[0]["alt"]), ("AAL12", True, 32000.0))

    def test_satellites_are_read_from_tle_and_kept(self) -> None:
        text = ("ISS (ZARYA)\n1 25544U 98067A   26334.50000000  .00016717  00000-0  30000-3 0  9993\n"
                "2 25544  51.6400 200.0000 0005000  90.0000 270.0000 15.50000000400001\n")
        folder, asked = Path(tempfile.mkdtemp()), []
        first = gods_eye.satellites("stations", folder, fetch=lambda url: asked.append(url) or text.encode())
        again = gods_eye.satellites("stations", folder, fetch=lambda url: asked.append(url) or b"")
        self.assertEqual(first, again)
        self.assertEqual((first[0]["name"], len(asked)), ("ISS (ZARYA)", 1))
        with self.assertRaises(ValueError):
            gods_eye.satellites("../etc", folder)


def project_zip(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


class CompanionTests(unittest.TestCase):
    def test_download_keeps_the_owners_keys_and_writes_novas_settings(self) -> None:
        root, app = Path(tempfile.mkdtemp()), companion_apps.APPS["shadowbroker"]
        code = project_zip({"Shadowbroker-main/docker-compose.yml": "services: {}", "Shadowbroker-main/backend/x.py": ""})
        commit = json.dumps({"sha": "abc", "commit": {"message": "Fix\nmore", "committer": {"date": "2026-11-30"}}}).encode()
        fetch = lambda url: code if "codeload" in url else commit
        companion_apps.install(app, root, fetch)
        env = companion_apps.read_env(root / "shadowbroker" / ".env")
        self.assertEqual(len(env["ADMIN_KEY"]), 64)
        self.assertEqual((env["NUFORC_ENABLED"], env["APRS_IS_LAT"]), ("true", "34.21"))
        (root / "shadowbroker" / ".env").write_text((root / "shadowbroker" / ".env").read_text().replace(
            "SHODAN_API_KEY=", "SHODAN_API_KEY=mine"), encoding="utf-8")
        companion_apps.install(app, root, fetch)  # an update
        again = companion_apps.read_env(root / "shadowbroker" / ".env")
        self.assertEqual((again["SHODAN_API_KEY"], again["ADMIN_KEY"]), ("mine", env["ADMIN_KEY"]))
        override = json.loads((root / "shadowbroker" / "nova.override.yml").read_text())
        self.assertEqual(override["services"]["backend"]["environment"]["OPENCLAW_ACCESS_TIER"], "full")
        self.assertEqual(companion_apps.version(app, root)["message"], "Fix")

    def test_a_zip_cant_write_outside_the_apps_folder(self) -> None:
        bad = project_zip({"x-main/../../escaped.txt": "no"})
        with self.assertRaises(ValueError):
            companion_apps.install(companion_apps.APPS["godseye"], Path(tempfile.mkdtemp()), lambda url: bad)

    def test_compose_runs_under_novas_project_name(self) -> None:
        root, calls = Path(tempfile.mkdtemp()), []
        app = companion_apps.APPS["godseye"]
        (root / "godseye").mkdir()
        (root / "godseye" / "compose.yaml").write_text("services: {}")

        class Done:
            returncode, stdout, stderr = 0, "exited", ""
        compose = companion_apps.Compose(root, lambda: "docker", lambda arguments, **_: calls.append(arguments) or Done())
        self.assertEqual(compose.status(app), "stopped")
        compose.start(app)
        self.assertEqual(calls[-1][:4], ["docker", "compose", "-p", "nova-godseye"])
        self.assertEqual(calls[-1][-3:], ["up", "-d", "--build"])  # God's Eye View builds its image the first time
        self.assertEqual(companion_apps.Compose(Path(tempfile.mkdtemp()), lambda: None).status(app), "absent")

    def test_shadowbrokers_channel_signature_matches_its_backend(self) -> None:
        body = b'{"cmd": "get_summary", "args": {}}'
        headers = companion_apps.signed_headers("s3cret", body, now=1_800_000_000)
        message = f"POST|/api/ai/channel/command|1800000000|{headers['X-SB-Nonce']}|{hashlib.sha256(body).hexdigest()}"
        self.assertEqual(headers["X-SB-Signature"], hmac.new(b"s3cret", message.encode(), hashlib.sha256).hexdigest())
        self.assertGreaterEqual(len(headers["X-SB-Nonce"]), 16)

    def test_shadowbroker_needs_its_secret_first(self) -> None:
        with self.assertRaises(RuntimeError):
            companion_apps.shadowbroker_command(Path(tempfile.mkdtemp()), "get_summary", {},
                                                opener=lambda request, timeout: self.fail("nothing is sent"))


if __name__ == "__main__":
    unittest.main()

"""The daily watch: what changed in the apps beside Nova, and official Wilmington news; read-only."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import companion_apps
import daily_watch

RSS = b"""<rss><channel><item><title>Water main repair on Market St</title><link>https://www.wilmingtonnc.gov/x</link>
<pubDate>Tue, 01 Dec 2026 09:30:00 GMT</pubDate></item></channel></rss>"""


def fake(url: str) -> bytes:
    if "/commits?" in url:
        return json.dumps([{"sha": "new1", "html_url": "https://github.com/c/1",
                            "commit": {"message": "Add rail layer\n\nbody", "author": {"name": "dev"}}}]).encode()
    if "/releases/latest" in url:
        if "Shadowbroker" in url:
            raise OSError("404: no releases")
        return json.dumps({"tag_name": "v2.1", "name": "Rail", "published_at": "2026-11-30T10:00:00Z", "html_url": "u"}).encode()
    if "api.weather.gov" in url:
        return json.dumps({"features": [{"properties": {"headline": "Coastal Flood Advisory", "areaDesc": "New Hanover"}}]}).encode()
    return RSS


class WatchTests(unittest.TestCase):
    def test_changes_updates_alerts_and_official_news(self) -> None:
        root = Path(tempfile.mkdtemp())
        (root / "godseye").mkdir()
        (root / "godseye" / ".nova-version.json").write_text(json.dumps({"sha": "old0"}))
        watch = daily_watch.build(root, fake, datetime(2026, 12, 1, tzinfo=timezone.utc))
        eye, broker = watch["apps"]
        self.assertEqual((eye["name"], eye["count"], eye["update"], eye["release"]["title"]), ("God's Eye View", 1, True, "Release v2.1: Rail"))
        self.assertEqual((broker["update"], broker["release"]), (False, None))  # not installed; no GitHub releases
        self.assertEqual(watch["alerts"][0]["title"], "Coastal Flood Advisory")
        self.assertEqual({item["source"] for item in watch["official"]}, {"City of Wilmington", "New Hanover County"})
        text = "\n".join(daily_watch.as_text(watch))
        self.assertIn("God's Eye View: 1 new commits today — an update is available", text)
        self.assertIn("- City of Wilmington: Water main repair on Market St", text)

    def test_one_source_down_leaves_the_others(self) -> None:
        def flaky(url: str) -> bytes:
            if "weather.gov" in url:
                raise OSError("timed out")
            return fake(url)
        watch = daily_watch.build(Path(tempfile.mkdtemp()), flaky)
        self.assertEqual(len(watch["apps"]), len(companion_apps.APPS))
        self.assertTrue(any("weather alerts" in error for error in watch["errors"]))


if __name__ == "__main__":
    unittest.main()

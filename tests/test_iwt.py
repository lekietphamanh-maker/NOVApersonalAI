"""IWT: the dry run's verdicts from what the gates would say, with GitHub and pages replaced by fixed answers."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import iwt
import nosa_finder

NOW = datetime(2026, 12, 14, 12, 0)
VOICE_README = "Speech to text with whisper, wake word and voice activity detection for a voice assistant."


def github(repo: str = "acme/talk", spdx: str = "MIT", readme: str = VOICE_README, archived: bool = False,
           pushed: str = "2026-11-30T10:00:00Z", description: str = "Fast speech recognition"):
    calls: list[str] = []

    def get(url: str, accept: str) -> bytes:
        calls.append(url)
        if url.endswith("/readme"):
            return readme.encode()
        if "/commits/" in url:
            return json.dumps({"sha": "abc1234567890"}).encode()
        if url == f"{iwt.GITHUB}/repos/{repo}":
            return json.dumps({"full_name": repo, "default_branch": "main", "license": {"spdx_id": spdx},
                               "stargazers_count": 4200, "pushed_at": pushed, "archived": archived, "size": 900,
                               "description": description}).encode()
        raise AssertionError(f"unexpected fetch {url}")
    get.calls = calls  # type: ignore[attr-defined]
    return get


class IwtTests(unittest.TestCase):
    def setUp(self) -> None:
        self.vault, self.checkout = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (self.checkout / "requirements.txt").write_text("numpy>=2\nfaster-whisper==1.1\n", encoding="utf-8")
        (self.checkout / "app.py").write_text('URL = "https://api.github.com/x"\n', encoding="utf-8")

    def check(self, text: str, get=None, page: str = "", summarize=None) -> dict:  # noqa: ANN001
        return iwt.check(text, self.vault, self.checkout, get or github(), lambda html, url: page or html,
                         summarize, NOW)

    def test_what_was_pasted(self) -> None:
        self.assertEqual("acme/talk", iwt.read_target("look at https://github.com/acme/talk.git please").repo)
        self.assertEqual("acme/talk", iwt.read_target("acme/talk").repo)
        self.assertEqual("page", iwt.read_target("https://example.org/post").kind)
        self.assertEqual("idea", iwt.read_target("a timer that reads my calendar").kind)

    def test_an_mit_repo_that_fits_is_worth_adding_and_its_code_may_be_copied(self) -> None:
        report = self.check("https://github.com/acme/talk", summarize=lambda text: "Adds faster wake words.")
        self.assertEqual("add it", report["verdict"])
        self.assertIn("MIT license: Nova may copy its code", report["pros"][0])
        self.assertTrue(any("Voice & speech" in pro for pro in report["pros"]))
        self.assertEqual({"url": "https://github.com/acme/talk", "commit": "abc1234567890", "spdx": "MIT"},
                         report["source"])
        self.assertIn("the writer sees its code", report["plan"][0])
        self.assertEqual("Adds faster wake words.", report["summary"])
        self.assertTrue((self.vault / iwt.FOLDER / f"{report['id']}.md").read_text(encoding="utf-8")
                        .startswith("# IWT: acme/talk"))

    def test_gpl_is_ideas_only_and_new_hosts_or_packages_are_cons(self) -> None:
        readme = VOICE_README + "\npip install fancyvoice\nCalls https://api.voicecloud.io/v1 for models."
        report = self.check("acme/talk", github(spdx="GPL-3.0", readme=readme))
        self.assertEqual("your call", report["verdict"])
        cons = " ".join(report["cons"])
        self.assertIn("GPL-3.0 license: ideas only", cons)
        self.assertIn("api.voicecloud.io", cons)
        self.assertIn("fancyvoice", cons)
        self.assertNotIn("faster-whisper", cons)

    def test_the_never_list_is_refused_and_cannot_be_queued(self) -> None:
        report = self.check("a scraper that does Cloudflare bypass for any site")
        self.assertEqual("refused", report["verdict"])
        with self.assertRaisesRegex(ValueError, "never list"):
            iwt.enter_self_update(self.vault, report["id"])

    def test_locked_zone_archived_and_no_fit(self) -> None:
        self.assertEqual("your call", self.check("wake word and transcription that remembers my api keys")["verdict"])
        self.assertEqual("skip", self.check("acme/talk", github(archived=True))["verdict"])
        self.assertEqual("skip", self.check("a recipe for banana bread")["verdict"])

    def test_a_social_post_about_a_repo_judges_the_repo(self) -> None:
        get = github()

        def fetch(url: str, accept: str) -> bytes:
            return b"<p>new voice repo</p>" if "tiktok" in url else get(url, accept)
        report = self.check("https://www.tiktok.com/@dev/video/1", fetch,
                            page="Wake word demo, code at github.com/acme/talk")
        self.assertEqual("acme/talk", report["title"])
        self.assertIsNotNone(report["source"])

    def test_enter_self_update_queues_it_once_and_says_when_auto_mode_is_missing(self) -> None:
        report = self.check("https://github.com/acme/talk")
        self.assertIn("doesn't run on this PC", iwt.enter_self_update(self.vault, report["id"]))
        (self.vault / "auto" / "allowed_hosts.txt").write_text("github.com\n", encoding="utf-8")
        self.assertIn("within the hour", iwt.enter_self_update(self.vault, report["id"]))
        work = nosa_finder.iwt_work(self.vault)
        self.assertEqual(1, len(work))
        self.assertEqual("MIT", work[0].source.spdx)
        self.assertIn("The owner wants this in Nova: acme/talk", work[0].task.detail)
        self.assertTrue(iwt.reports(self.vault)[0]["queued"])
        with self.assertRaises(ValueError):
            iwt.enter_self_update(self.vault, "../../etc")

    def test_the_main_pc_sends_it_to_the_laptops_auto_mode_through_the_shared_folder(self) -> None:
        shared, laptop_vault, laptop_data = (Path(tempfile.mkdtemp()) for _ in range(3))
        report = self.check("https://github.com/acme/talk")
        self.assertIn("other PC", iwt.enter_self_update(self.vault, report["id"], shared, "DESKTOP-1"))
        iwt.enter_self_update(self.vault, report["id"], shared, "DESKTOP-1")  # twice: still once
        self.assertEqual([report["id"]], [entry["id"] for entry in
                                          json.loads((shared / ".nova/iwt/DESKTOP-1.json").read_text(encoding="utf-8"))])
        self.assertEqual([], nosa_finder.iwt_work(laptop_vault))
        work = nosa_finder.iwt_work(laptop_vault, shared)
        self.assertEqual([report["id"]], [item.task.id for item in work])
        self.assertEqual("MIT", work[0].source.spdx)
        self.assertIsNone(nosa_finder.shared_folder(laptop_data))
        (laptop_data / "alfred_settings.json").write_text(json.dumps({"share_pcs": True, "second_brain_vault": str(shared)}),
                                                         encoding="utf-8")
        self.assertEqual(shared, nosa_finder.shared_folder(laptop_data))


if __name__ == "__main__":
    unittest.main()

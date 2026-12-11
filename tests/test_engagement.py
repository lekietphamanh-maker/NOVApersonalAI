from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from engagement import Engagements, host_of, rules_text

NOON = datetime(2026, 12, 11, 12, 0)


class EngagementTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.book = Engagements(Path(folder.name) / "engagements.json")

    def test_this_pc_needs_no_engagement(self) -> None:
        for target in ("http://localhost:3000", "127.0.0.1:8080", "http://host.docker.internal:5000"):
            with self.subTest(target=target):
                self.assertEqual(self.book.problem(target, "exploit", NOON), "")

    def test_anything_else_needs_a_signed_engagement(self) -> None:
        self.assertIn("isn't in a signed engagement", self.book.problem("http://192.168.1.20:8000", "exploit", NOON))

    def test_a_domain_that_only_looks_local_still_needs_one(self) -> None:
        for target in ("http://127.example.com", "https://localhost.example.com", "http://127.0.0.1.nip.io:8080"):
            with self.subTest(target=target):
                self.assertIn("isn't in a signed engagement", self.book.problem(target, "exploit", NOON))

    def test_a_signed_engagement_covers_its_scope_for_its_window_only(self) -> None:
        self.book.sign(["192.168.1.20"], hours=8, now=NOON)
        self.assertEqual(self.book.problem("http://192.168.1.20:8000/login", "exploit", NOON + timedelta(hours=7)), "")
        self.assertIn("isn't in a signed", self.book.problem("192.168.1.21", "exploit", NOON))
        self.assertIn("isn't in a signed", self.book.problem("192.168.1.20", "exploit", NOON + timedelta(hours=9)))
        self.assertIn("isn't in a signed", self.book.problem("192.168.1.20", "exploit", NOON - timedelta(minutes=1)))

    def test_scope_takes_subdomains_and_networks(self) -> None:
        self.book.sign(["*.lab.example", "10.0.5.0/24"], now=NOON)
        self.assertEqual(self.book.problem("https://app.lab.example", "recon", NOON), "")
        self.assertEqual(self.book.problem("10.0.5.77", "recon", NOON), "")
        self.assertIn("isn't in a signed", self.book.problem("https://lab.example.evil.com", "recon", NOON))
        self.assertIn("isn't in a signed", self.book.problem("10.0.6.1", "recon", NOON))

    def test_a_forbidden_action_is_refused_by_name(self) -> None:
        self.book.sign(["192.168.1.20"], forbidden=("exploit",), now=NOON)
        self.assertEqual(self.book.problem("192.168.1.20", "recon", NOON), "")
        self.assertIn("forbid prove a hole", self.book.problem("192.168.1.20", "exploit", NOON))

    def test_signing_is_kept_and_needs_a_scope_and_known_actions(self) -> None:
        self.book.sign(["192.168.1.20"], now=NOON)
        self.book.sign(["192.168.1.30"], now=NOON + timedelta(days=1))
        self.assertEqual([row.scope for row in Engagements(self.book.path).all()], [("192.168.1.20",), ("192.168.1.30",)])
        with self.assertRaises(ValueError):
            self.book.sign([" "], now=NOON)
        with self.assertRaises(ValueError):
            self.book.sign(["192.168.1.20"], forbidden=("everything",), now=NOON)

    def test_a_broken_file_reads_as_no_engagements(self) -> None:
        self.book.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.book.all(), [])

    def test_host_of_and_the_text_the_owner_signs(self) -> None:
        self.assertEqual(host_of("HTTP://NAS.local:5000/x"), "nas.local")
        self.assertIn("nas.local only, for the next 8 hours", rules_text("http://nas.local:5000"))
        self.assertIn("written permission", rules_text("nas.local"))


if __name__ == "__main__":
    unittest.main()

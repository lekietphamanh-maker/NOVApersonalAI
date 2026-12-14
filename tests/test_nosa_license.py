"""NOSA's license gate: permissive code may be copied with credit, anything else is ideas only and copied runs of its
code are refused; self-coding never writes licenses/ itself."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import nosa_license

ORIGINAL = """def smooth_volume(samples, window):
    total = sum(samples[:window])
    averages = [total / window]
    for index in range(window, len(samples)):
        total += samples[index] - samples[index - window]
        averages.append(total / window)
    return averages
"""


def source_folder() -> Path:
    folder = Path(tempfile.mkdtemp())
    (folder / "audio.py").write_text(ORIGINAL, encoding="utf-8")
    (folder / "LICENSE").write_text("MIT License\nCopyright (c) someone\n", encoding="utf-8")
    return folder


def diff_adding(name: str, text: str) -> str:
    return f"diff --git a/{name} b/{name}\n--- a/{name}\n+++ b/{name}\n" + "".join(f"+{line}\n" for line in text.splitlines())


class LicenseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = source_folder()
        self.mit = nosa_license.Source("https://github.com/someone/audio", "abc123", "MIT")
        self.gpl = nosa_license.Source("https://github.com/someone/audio", "abc123", "GPL-3.0")

    def test_which_licenses_allow_copying(self) -> None:
        self.assertTrue(self.mit.may_copy)
        self.assertTrue(nosa_license.Source("u/a/b", "c", "Apache-2.0").may_copy)
        self.assertFalse(self.gpl.may_copy)
        self.assertFalse(nosa_license.Source("u/a/b", "c", "NOASSERTION").may_copy)
        self.assertFalse(nosa_license.Source("u/a/b", "c", "").may_copy)

    def test_copied_gpl_code_is_refused_even_reindented(self) -> None:
        copied = "\n".join("  " + line for line in ORIGINAL.splitlines())
        ok, detail = nosa_license.judge_against(diff_adding("music.py", copied), self.gpl, self.folder)
        self.assertFalse(ok)
        self.assertIn("ideas only", detail)

    def test_own_code_from_a_gpl_idea_passes(self) -> None:
        own = "def rolling_mean(values, size):\n    return [sum(values[i:i + size]) / size for i in range(len(values))]\n"
        self.assertTrue(nosa_license.judge_against(diff_adding("music.py", own), self.gpl, self.folder)[0])

    def test_copied_mit_code_needs_credit(self) -> None:
        ok, detail = nosa_license.judge_against(diff_adding("music.py", ORIGINAL), self.mit, self.folder)
        self.assertFalse(ok)
        self.assertIn("without crediting it in music.py", detail)
        credited = f"# Adapted from {self.mit.url} (MIT)\n{ORIGINAL}"
        self.assertTrue(nosa_license.judge_against(diff_adding("music.py", credited), self.mit, self.folder)[0])

    def test_nosa_writes_the_license_file_and_self_coding_may_not(self) -> None:
        checkout = Path(tempfile.mkdtemp())
        path = nosa_license.record_license(checkout, self.mit, self.folder)
        self.assertEqual(checkout / "licenses" / "someone-audio-MIT.txt", path)
        self.assertIn("MIT License", path.read_text(encoding="utf-8"))
        self.assertIsNone(nosa_license.record_license(checkout, self.gpl, self.folder))
        ok, detail = nosa_license.license_judge(self.mit, self.folder)(checkout, ["licenses/x.txt"])
        self.assertFalse(ok)

    def test_the_license_file_name_stays_inside_licenses_whatever_the_source_url(self) -> None:
        names = [nosa_license.Source(url, "", "MIT").license_file() for url in
                 ("https://github.com/acme/talk/", "C:\\Users\\me\\Temp\\tmp1\\source", "a/b\\..\\..\\x", "..")]
        self.assertEqual(["licenses/acme-talk-MIT.txt", "licenses/tmp1-source-MIT.txt", "licenses/b-x-MIT.txt",
                          "licenses/source-MIT.txt"], names)


if __name__ == "__main__":
    unittest.main()

"""Claude-BugHunter: the web tier leaves out the attack-other-orgs skills, the full tier includes them behind the
authorization gate, removal only touches what Nova installed, and a crafted zip can't escape the folder."""
from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import bughunter


def pack_zip(skills: list[str], version: str = "2.1.0") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("Claude-BugHunter-main/.claude-plugin/marketplace.json",
                         '{"metadata": {"version": "' + version + '"}}')
        archive.writestr("Claude-BugHunter-main/cbh/cli.py", "print('cbh')\n")
        for name in skills:
            archive.writestr(f"Claude-BugHunter-main/skills/{name}/SKILL.md", f"---\nname: {name}\n---\nbody")
    return buffer.getvalue()


SKILLS = ["hunt-idor", "hunt-sqli", "triage-validation", "report-writing", "m365-entra-attack", "offensive-osint"]


class BugHunterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.home = Path(tempfile.mkdtemp()) / ".claude" / "skills"
        self.fetch = lambda url: pack_zip(SKILLS)

    def test_web_tier_leaves_out_the_attack_other_orgs_skills(self) -> None:
        state = bughunter.install("web", self.root, self.home, self.fetch)
        here = {path.name for path in self.home.iterdir()}
        self.assertIn("hunt-idor", here)
        self.assertIn("triage-validation", here)
        self.assertNotIn("m365-entra-attack", here)  # enterprise chain: full only
        self.assertNotIn("offensive-osint", here)     # people-OSINT: full only
        self.assertEqual((state.tier, state.installed, state.authorized), ("web", True, False))

    def test_full_tier_adds_them_and_records_version(self) -> None:
        state = bughunter.install("full", self.root, self.home, self.fetch)
        here = {path.name for path in self.home.iterdir()}
        self.assertTrue({"m365-entra-attack", "offensive-osint"} <= here)
        self.assertEqual((state.tier, state.skills, state.version), ("full", len(SKILLS), "2.1.0"))

    def test_dropping_to_web_removes_the_advanced_skills(self) -> None:
        bughunter.install("full", self.root, self.home, self.fetch)
        bughunter.install("web", self.root, self.home, self.fetch)
        self.assertFalse((self.home / "m365-entra-attack").exists())
        self.assertTrue((self.home / "hunt-idor").exists())

    def test_remove_only_touches_novas_skills(self) -> None:
        (self.home).mkdir(parents=True)
        (self.home / "my-own-skill").mkdir()  # the owner's own skill, not from Nova
        bughunter.install("web", self.root, self.home, self.fetch)
        bughunter.remove(self.root, self.home)
        self.assertFalse((self.home / "hunt-idor").exists())
        self.assertTrue((self.home / "my-own-skill").exists())
        self.assertFalse(bughunter.state(self.root, self.home).installed)

    def test_authorize_is_recorded(self) -> None:
        bughunter.install("full", self.root, self.home, self.fetch)
        bughunter.authorize(self.root, True)
        self.assertTrue(bughunter.state(self.root, self.home).authorized)

    def test_a_crafted_zip_cannot_escape_the_folder(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("Claude-BugHunter-main/../../escaped.txt", "no")
        with self.assertRaises(ValueError):
            bughunter.download(self.root, lambda url: buffer.getvalue())

    def test_run_shells_the_cbh_cli(self) -> None:
        bughunter.install("web", self.root, self.home, self.fetch)
        calls = []

        class Done:
            returncode, stdout, stderr = 0, "surface output", ""
        code, output = bughunter.run(self.root, "surface", ["target.com"], cwd=self.root,
                                     runner=lambda args, **_: calls.append(args) or Done())
        self.assertEqual((code, output), (0, "surface output"))
        self.assertEqual(calls[0][2:4], [str(bughunter.pack_dir(self.root) / "cbh" / "cli.py"), "surface"])

    def test_an_active_command_off_this_pc_needs_signed_rules_of_engagement(self) -> None:
        from engagement import Engagements
        bughunter.install("web", self.root, self.home, self.fetch)
        book = Engagements(self.root / "engagements.json")
        calls = []

        class Done:
            returncode, stdout, stderr = 0, "ok", ""

        def runner(args, **_options):
            calls.append(args)
            return Done()
        with self.assertRaisesRegex(PermissionError, "isn't in a signed engagement"):
            bughunter.run(self.root, "recon", ["https://app.lab.example"], cwd=self.root, runner=runner, engagements=book)
        book.sign(["*.lab.example"], forbidden=("hunt",))
        bughunter.run(self.root, "recon", ["https://app.lab.example"], cwd=self.root, runner=runner, engagements=book)
        with self.assertRaisesRegex(PermissionError, "forbid an active BugHunter hunt"):
            bughunter.run(self.root, "recon", ["https://app.lab.example", "--hunt"], cwd=self.root, runner=runner,
                          engagements=book)
        bughunter.run(self.root, "recon", ["http://localhost:3000", "--hunt"], cwd=self.root, runner=runner,
                      engagements=book)
        self.assertEqual(len(calls), 2)


class GateTests(unittest.TestCase):
    """The install action asks before the full arsenal."""

    def setUp(self) -> None:
        import bughunter_actions

        class App(bughunter_actions.BugHunterActions):
            def __init__(self) -> None:
                self.root = Path(tempfile.mkdtemp())
                self.home = Path(tempfile.mkdtemp())
                self.settings = {}

            def _data_folder(self):
                return self.root

            def _skills_home(self):
                return self.home
        self.app = App()

    def test_full_install_asks_first(self) -> None:
        answer = self.app._act_bughunter_install({"full": True})
        self.assertIn("authoriz", answer["text"].lower())
        self.assertFalse(answer["ok"])


if __name__ == "__main__":
    unittest.main()

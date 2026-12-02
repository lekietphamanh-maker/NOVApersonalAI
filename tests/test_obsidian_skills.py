"""claude-obsidian: the shared skill-pack installer downloads the pack, copies its skills into Claude Code's folder,
leaves the owner's own skills alone, and a crafted zip can't escape the folder."""
from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import obsidian_skills
import skill_pack


def pack_zip(skills: list[str], version: str = "3.0.1") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("claude-obsidian-main/.claude-plugin/plugin.json", '{"version": "' + version + '"}')
        for name in skills:
            archive.writestr(f"claude-obsidian-main/skills/{name}/SKILL.md", f"---\nname: {name}\n---\nbody")
    return buffer.getvalue()


SKILLS = ["wiki", "wiki-ingest", "wiki-query", "wiki-lint", "wiki-retrieve", "autoresearch", "canvas"]


class ObsidianTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.home = Path(tempfile.mkdtemp()) / ".claude" / "skills"
        self.fetch = lambda url: pack_zip(SKILLS)

    def test_install_copies_every_skill_and_reads_version(self) -> None:
        result = obsidian_skills.install(self.root, self.home, self.fetch)
        self.assertEqual((result["installed"], result["skills"], result["version"]), (True, len(SKILLS), "3.0.1"))
        self.assertTrue((self.home / "wiki-ingest").is_dir())

    def test_remove_leaves_the_owners_own_skills(self) -> None:
        self.home.mkdir(parents=True)
        (self.home / "my-own-skill").mkdir()
        obsidian_skills.install(self.root, self.home, self.fetch)
        obsidian_skills.remove(self.root, self.home)
        self.assertFalse((self.home / "wiki").exists())
        self.assertTrue((self.home / "my-own-skill").exists())
        self.assertFalse(obsidian_skills.state(self.root, self.home)["installed"])

    def test_reinstall_replaces_and_does_not_pile_up(self) -> None:
        obsidian_skills.install(self.root, self.home, lambda url: pack_zip(SKILLS))
        obsidian_skills.install(self.root, self.home, lambda url: pack_zip(["wiki", "think"], version="3.1.0"))
        here = {path.name for path in self.home.iterdir()}
        self.assertEqual(here, {"wiki", "think"})
        self.assertEqual(obsidian_skills.state(self.root, self.home)["version"], "3.1.0")

    def test_a_crafted_zip_cannot_escape(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("claude-obsidian-main/../../escaped.txt", "no")
        with self.assertRaises(ValueError):
            skill_pack.download(obsidian_skills.PACK, self.root, lambda url: buffer.getvalue())


if __name__ == "__main__":
    unittest.main()

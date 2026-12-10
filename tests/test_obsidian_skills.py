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


def pack_zip(skills: list[str], version: str = "3.0.1", top: str = "claude-obsidian-main",
             folder: str = "skills") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{top}/.claude-plugin/plugin.json", '{"version": "' + version + '"}')
        for name in skills:
            archive.writestr(f"{top}/{folder}/{name}/SKILL.md", f"---\nname: {name}\n---\nbody")
    return buffer.getvalue()


FORMAT_SKILLS = ["obsidian-markdown", "obsidian-bases", "json-canvas", "obsidian-cli", "obsidian-headless", "defuddle"]


def both(skills: list[str], version: str = "3.0.1", format_skills: list[str] = FORMAT_SKILLS):  # noqa: ANN201
    """A fetch that serves claude-obsidian or obsidian-skills (its real layout) by the address asked for."""
    return lambda url: (pack_zip(format_skills, "1.0.0", "obsidian-skills-main", "plugins/obsidian/skills")
                        if "obsidianmd/obsidian-skills" in url else pack_zip(skills, version))


SKILLS = ["wiki", "wiki-ingest", "wiki-query", "wiki-lint", "wiki-retrieve", "autoresearch", "canvas"]


class ObsidianTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.home = Path(tempfile.mkdtemp()) / ".claude" / "skills"
        self.fetch = both(SKILLS)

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
        obsidian_skills.install(self.root, self.home, both(SKILLS))
        obsidian_skills.install(self.root, self.home, both(["wiki", "think"], version="3.1.0"))
        here = {path.name for path in self.home.iterdir()}
        self.assertEqual(here, {"wiki", "think", "obsidian-markdown", "obsidian-bases", "json-canvas"})
        self.assertEqual(obsidian_skills.state(self.root, self.home)["version"], "3.1.0")

    def test_only_the_three_format_skills_install_next_to_claude_obsidian(self) -> None:
        result = obsidian_skills.install(self.root, self.home, self.fetch)
        self.assertEqual(result["format_skills"], 3)  # no CLI, headless sync or web clipping
        self.assertFalse((self.home / "obsidian-headless").exists())
        self.assertTrue((self.home / "obsidian-bases" / "SKILL.md").is_file())
        obsidian_skills.remove(self.root, self.home)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_an_empty_obsidian_skills_download_is_an_error_not_a_silent_half_install(self) -> None:
        with self.assertRaises(ValueError):
            obsidian_skills.install(self.root, self.home, both(SKILLS, format_skills=[]))

    def test_a_crafted_zip_cannot_escape(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("claude-obsidian-main/../../escaped.txt", "no")
        with self.assertRaises(ValueError):
            skill_pack.download(obsidian_skills.PACK, self.root, lambda url: buffer.getvalue())


if __name__ == "__main__":
    unittest.main()

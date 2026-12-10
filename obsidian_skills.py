"""Two Claude Code skill packs for the second brain, installed together on the owner's OK:
- claude-obsidian (github.com/AgriciDaniel/claude-obsidian, MIT): ingest sources into linked pages, query the vault
  read-only, lint dead links and orphans, local BM25 retrieval, bounded research, canvases, filing modes.
- obsidian-skills (github.com/obsidianmd/obsidian-skills, formerly kepano/obsidian-skills, MIT): how to write Obsidian
  Markdown, properties, Bases and JSON Canvas correctly, so what Claude Code writes into the vault has no broken
  wikilinks or properties. Only those three skills: its CLI, headless-sync and web-clipping skills are left out
  (headless sync waits for the F16 privacy check).
The skills run inside Nova's Claude Code. Installed and removed through skill_pack; their code is unchanged.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import skill_pack

PACK = skill_pack.Pack("claude-obsidian", "claude-obsidian", "AgriciDaniel/claude-obsidian")
FORMAT_PACK = skill_pack.Pack("obsidian-format", "obsidian-skills", "obsidianmd/obsidian-skills",
                              source="plugins/obsidian/skills")
FORMAT_SKILLS = ("obsidian-markdown", "obsidian-bases", "json-canvas")


def _format_root(root: Path) -> Path:
    return root / "format"  # its own download folder and manifest, next to claude-obsidian's


def install(root: Path, skills_home: Path, fetch: Callable[[str], bytes] = skill_pack._fetch) -> dict[str, Any]:
    version = skill_pack.download(PACK, root, fetch)
    ours = skill_pack.available(PACK, root)
    skill_pack.install(PACK, ours, root, skills_home, version)
    format_root = _format_root(root)
    format_version = skill_pack.download(FORMAT_PACK, format_root, fetch)
    format_skills = [name for name in skill_pack.available(FORMAT_PACK, format_root)
                     if name in FORMAT_SKILLS and name not in ours]
    if not format_skills:
        raise ValueError("obsidian-skills had no skills in its download: its layout may have changed")
    skill_pack.install(FORMAT_PACK, format_skills, format_root, skills_home, format_version)
    return state(root, skills_home)


def remove(root: Path, skills_home: Path) -> None:
    skill_pack.remove(PACK, root, skills_home)
    skill_pack.remove(FORMAT_PACK, _format_root(root), skills_home)


def state(root: Path, skills_home: Path) -> dict[str, Any]:
    data = skill_pack.read_manifest(PACK, root)
    count = skill_pack.installed_count(PACK, root, skills_home)
    format_count = skill_pack.installed_count(FORMAT_PACK, _format_root(root), skills_home)
    return {"installed": count > 0, "skills": count, "version": str(data.get("version", "")),
            "format_skills": format_count}

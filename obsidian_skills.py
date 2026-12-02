"""claude-obsidian (github.com/AgriciDaniel/claude-obsidian, MIT): a Claude Code skill pack that makes Claude an AI
second brain for Obsidian — ingest sources into linked pages, query the vault read-only, lint dead links and orphans,
local BM25 retrieval, bounded research, canvases, filing modes. Nova installs it on the owner's OK to upgrade its own
second brain; the skills run inside Nova's Claude Code. Installed and removed through skill_pack; its code is unchanged.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import skill_pack

PACK = skill_pack.Pack("claude-obsidian", "claude-obsidian", "AgriciDaniel/claude-obsidian")


def install(root: Path, skills_home: Path, fetch: Callable[[str], bytes] = skill_pack._fetch) -> dict[str, Any]:
    version = skill_pack.download(PACK, root, fetch)
    skill_pack.install(PACK, skill_pack.available(PACK, root), root, skills_home, version)
    return state(root, skills_home)


def remove(root: Path, skills_home: Path) -> None:
    skill_pack.remove(PACK, root, skills_home)


def state(root: Path, skills_home: Path) -> dict[str, Any]:
    data = skill_pack.read_manifest(PACK, root)
    count = skill_pack.installed_count(PACK, root, skills_home)
    return {"installed": count > 0, "skills": count, "version": str(data.get("version", ""))}

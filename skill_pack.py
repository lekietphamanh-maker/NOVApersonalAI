"""Install a Claude Code skill pack from GitHub into Claude Code's own skills folder, so Nova's Claude Code (the plan
brain, Shannon's deep hunt, second-brain work) gains its skills. Nova downloads the pack on the owner's OK, copies a
chosen set of skill folders, and tracks which it added, so removal never touches the owner's own skills.

Shared by bughunter.py (security skills, tiered) and the second-brain pack (claude-obsidian). The pack's own code and
rules are never changed; Nova only picks which skills are installed.
"""
from __future__ import annotations

import io
import json
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.request import Request, urlopen
from atomic_file import atomic_write

USER_AGENT = "Nova-Skill-Pack/1.0"
MAX_ZIP_BYTES = 60_000_000


@dataclass(frozen=True)
class Pack:
    id: str
    name: str
    repo: str                 # owner/name on GitHub
    branch: str = "main"
    source: str = "skills"    # the folder in the repo that holds the skill directories
    licence: str = "MIT"

    @property
    def page(self) -> str:
        return f"https://github.com/{self.repo}"

    @property
    def manifest(self) -> str:
        return f".nova-{self.id}.json"  # which skills Nova installed for this pack


def _fetch(url: str, limit: int = MAX_ZIP_BYTES) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as response:
        return response.read(limit)


def pack_dir(root: Path) -> Path:
    return root / "pack"


def skills_source(pack: Pack, root: Path) -> Path:
    return pack_dir(root) / pack.source


def _version(where: Path) -> str:
    for relative, keys in ((".claude-plugin/plugin.json", ("version",)),
                           (".claude-plugin/marketplace.json", ("metadata", "version")),
                           ("package.json", ("version",))):
        try:
            data = json.loads((where / relative).read_text(encoding="utf-8"))
            for key in keys:
                data = data[key]
            return str(data)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return ""


def download(pack: Pack, root: Path, fetch: Callable[[str], bytes] = _fetch) -> str:
    """Fetch the pack from GitHub as a zip into <root>/pack (replacing any older copy); return its version."""
    archive = zipfile.ZipFile(io.BytesIO(fetch(f"https://codeload.github.com/{pack.repo}/zip/refs/heads/{pack.branch}")))
    where = pack_dir(root)
    if where.exists():
        shutil.rmtree(where)
    base = where.resolve()
    for member in archive.infolist():
        relative = member.filename.split("/", 1)[1] if "/" in member.filename else ""
        if not relative:
            continue
        target = (where / relative).resolve()
        if base not in target.parents and target != base:  # a crafted zip can't escape the folder
            raise ValueError(f"unsafe path in the download: {member.filename[:80]}")
        if member.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
    return _version(where)


def available(pack: Pack, root: Path) -> list[str]:
    source = skills_source(pack, root)
    return sorted(path.parent.name for path in source.glob("*/SKILL.md")) if source.is_dir() else []


def read_manifest(pack: Pack, root: Path) -> dict[str, Any]:
    try:
        return json.loads((root / pack.manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def install(pack: Pack, names: list[str], root: Path, skills_home: Path, version: str, extra: dict[str, Any] | None = None) -> None:
    """Copy the chosen skills into Claude Code's skills folder; replace what Nova put there before for this pack."""
    remove(pack, root, skills_home)
    skills_home.mkdir(parents=True, exist_ok=True)
    for name in names:
        target = skills_home / name
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(skills_source(pack, root) / name, target)
    atomic_write(root / pack.manifest, json.dumps({"skills": names, "version": version,
                                                  "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                  **(extra or {})}))


def remove(pack: Pack, root: Path, skills_home: Path) -> None:
    """Take out only the skills Nova installed for this pack (never the owner's own)."""
    for name in read_manifest(pack, root).get("skills", []):
        target = skills_home / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
    (root / pack.manifest).unlink(missing_ok=True)


def installed_count(pack: Pack, root: Path, skills_home: Path) -> int:
    return sum((skills_home / name).is_dir() for name in read_manifest(pack, root).get("skills", []))

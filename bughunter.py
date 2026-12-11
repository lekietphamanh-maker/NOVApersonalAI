"""Claude-BugHunter (github.com/elementalsouls/Claude-BugHunter, MIT): a bug-hunting / red-team skill bundle for
Claude Code. Nova downloads it on the owner's OK and copies a chosen set of skills into Claude Code's own skills
folder, so Nova's Claude Code (the plan brain, Shannon's deep hunt) knows the techniques.

Two tiers:
- "web": the safe web-app set — every hunt-* class plus triage/report/methodology. For the owner's own apps, the
  parked 14-attack checklist, and authorized web testing.
- "full": everything, including the enterprise attack chains (M365/Entra, Okta, vCenter, VPN appliances) and the
  people/company OSINT. These are for authorized red-team engagements only: the bundle's own scope allowlist
  (engine/scope.py, default-deny) and Nova's authorization gate stay in force, and active runs against anything
  that isn't the owner's own machine need the owner to confirm the target is in scope.

Nova never changes the bundle's code or its rules of engagement; it only picks which skills are installed.
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.request import Request, urlopen
from atomic_file import atomic_write
from data_folder import data_dir
from engagement import Engagements

REPO = "elementalsouls/Claude-BugHunter"
BRANCH = "main"
USER_AGENT = "Nova-BugHunter/1.0"
MAX_ZIP_BYTES = 60_000_000
MANIFEST = ".nova-bughunter.json"  # which skills Nova installed, and at which tier: so removal only touches those

# Attacking other organisations, not the owner's own app: only in the "full" tier, behind the authorization gate.
ADVANCED_ONLY = frozenset({
    "m365-entra-attack", "okta-attack", "vmware-vcenter-attack", "enterprise-vpn-attack", "cloud-iam-deep",
    "hunt-sharepoint", "hunt-ntlm-info", "supply-chain-attack-recon", "apk-redteam-pipeline", "ios-redteam-pipeline",
    "offensive-osint", "osint-methodology", "redteam-mindset", "redteam-report-template",
    "mid-engagement-ir-detection", "web3-audit", "meme-coin-audit",
})
# cbh subcommands that only read (no agent, no network writes): safe to run without the authorization gate.
READ_ONLY_COMMANDS = frozenset({"surface", "classify", "triage", "report", "scope"})


@dataclass(frozen=True)
class State:
    installed: bool
    tier: str
    skills: int
    version: str
    authorized: bool


def _fetch(url: str, limit: int = MAX_ZIP_BYTES) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as response:
        return response.read(limit)


def pack_dir(root: Path) -> Path:
    return root / "pack"


def skills_source(root: Path) -> Path:
    return pack_dir(root) / "skills"


def download(root: Path, fetch: Callable[[str], bytes] = _fetch) -> str:
    """Fetch the bundle from GitHub as a zip into <root>/pack (replacing any older copy)."""
    archive = zipfile.ZipFile(io.BytesIO(fetch(f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}")))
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
    try:
        plugin = json.loads((where / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        return str(plugin.get("metadata", {}).get("version") or "")
    except (OSError, ValueError, KeyError):
        return ""


def available(root: Path) -> list[str]:
    source = skills_source(root)
    return sorted(path.parent.name for path in source.glob("*/SKILL.md")) if source.is_dir() else []


def chosen(root: Path, tier: str) -> list[str]:
    """The skill folders a tier installs: "web" leaves out the attack-other-orgs set; "full" is everything."""
    everything = available(root)
    return everything if tier == "full" else [name for name in everything if name not in ADVANCED_ONLY]


def install(tier: str, root: Path, skills_home: Path, fetch: Callable[[str], bytes] = _fetch) -> State:
    """Download the bundle and copy the tier's skills into Claude Code's skills folder; replace what Nova put there."""
    version = download(root, fetch)
    remove(root, skills_home)  # clear Nova's earlier set first, so dropping to "web" removes the advanced skills
    skills_home.mkdir(parents=True, exist_ok=True)
    names = chosen(root, tier)
    for name in names:
        target = skills_home / name
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(skills_source(root) / name, target)
    atomic_write(root / MANIFEST, json.dumps({"tier": tier, "skills": names, "version": version,
                                             "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}))
    return state(root, skills_home)


def _manifest(root: Path) -> dict[str, Any]:
    try:
        return json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remove(root: Path, skills_home: Path) -> None:
    """Take out only the skills Nova installed (never the owner's own)."""
    for name in _manifest(root).get("skills", []):
        target = skills_home / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
    (root / MANIFEST).unlink(missing_ok=True)


def state(root: Path, skills_home: Path) -> State:
    data = _manifest(root)
    here = [name for name in data.get("skills", []) if (skills_home / name).is_dir()]
    return State(installed=bool(here), tier=str(data.get("tier", "")), skills=len(here),
                 version=str(data.get("version", "")), authorized=bool(data.get("authorized")))


def authorize(root: Path, yes: bool) -> None:
    """Record the owner's one-time confirmation that they are authorized for red-team targets off this machine."""
    data = _manifest(root)
    if not data:
        return
    data["authorized"] = bool(yes)
    atomic_write(root / MANIFEST, json.dumps(data))


def run(root: Path, command: str, extra: list[str], cwd: Path,
        runner: Callable[..., Any] = subprocess.run, timeout: float = 1800,
        engagements: Engagements | None = None) -> tuple[int, str]:
    """Run one cbh subcommand (the engine CLI) on the target `extra[0]`. READ_ONLY_COMMANDS run as they are; anything
    else aimed off this PC needs signed rules of engagement in effect for the target (PermissionError otherwise)."""
    if command not in READ_ONLY_COMMANDS and extra:
        book = engagements or Engagements(data_dir() / "engagements.json")
        problem = book.problem(extra[0], "hunt" if "--hunt" in extra else "recon")
        if problem:
            raise PermissionError(problem)
    cli = pack_dir(root) / "cbh" / "cli.py"
    if not cli.is_file():
        raise RuntimeError("BugHunter isn't downloaded yet.")
    flags = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform == "win32" else {}
    done = runner([sys.executable, "-I", str(cli), command, *extra], capture_output=True, text=True,
                  timeout=timeout, cwd=str(cwd), check=False, **flags)
    return done.returncode, (done.stdout or "") + (done.stderr or "")


def hackerone_add_command(root: Path, claude: str) -> list[str]:
    """The one-off `claude mcp add` for the HackerOne MCP (read-only; its token comes from the environment)."""
    server = pack_dir(root) / "mcp" / "hackerone" / "server.py"
    return [claude, "mcp", "add", "--scope", "user", "hackerone", "--", sys.executable, str(server)]

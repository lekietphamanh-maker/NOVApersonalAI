"""Big open-source apps Nova runs beside her, from their own code and Docker Compose files: the real God's Eye View
(the satellite map's "Real God's Eye View" button) and Shadowbroker (Advance mode). Their code never goes into Nova
(Shadowbroker is AGPL-3.0); Nova downloads it on the owner's OK, starts and stops it, and opens it in its own window.

Each lives in <data>/apps/<id>: the project's files, plus Nova's .env (random secrets, the features turned on) and
nova.override.yml (settings the project's compose file doesn't pass through). Both stay when the app is updated.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import secrets
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.request import Request, urlopen

USER_AGENT = "Nova-Companion-Apps/1.0"
MAX_ZIP_BYTES = 400_000_000
KEEP_ON_UPDATE = (".env", "nova.override.yml", ".nova-version.json")


@dataclass(frozen=True)
class ComposeApp:
    id: str
    name: str
    what: str
    repo: str                               # owner/name on GitHub
    branch: str
    licence: str
    open_url: str
    compose_file: str
    build: bool = False                     # the first start builds the image from the code (no ready image)
    env: tuple[tuple[str, str], ...] = ()   # written to .env (the owner can change them there)
    secrets: tuple[str, ...] = ()           # .env values Nova fills with a random secret once
    override: dict[str, dict[str, str]] = field(default_factory=dict)  # service -> environment the compose file lacks
    needs: str = ""                         # keys the owner adds for the parts that need them

    @property
    def page(self) -> str:
        return f"https://github.com/{self.repo}"


WILMINGTON = ("34.21", "-77.89")
APPS: dict[str, ComposeApp] = {
    "godseye": ComposeApp(
        "godseye", "God's Eye View", "The full 3D spy-satellite globe: Google 3D cities, cameras, transit, rail, radio, "
        "weather; talk to it.", "bilawalsidhu/gods-eye-view", "main", "MIT", "http://127.0.0.1:4173", "compose.yaml",
        build=True, needs="A free Cesium ion token turns on the 3D cities (its POWER UP panel)."),
    "shadowbroker": ComposeApp(
        "shadowbroker", "Shadowbroker", "Every public signal on one dark map: aircraft, ships, satellites, conflict, "
        "cameras, SAR ground change, radio, recon tools and an agent channel.", "BigBodyCobain/Shadowbroker", "main",
        "AGPL-3.0", "http://127.0.0.1:3000", "docker-compose.yml",
        # Every opt-in feature on (the owner's choice: "all functions"); the radio feeds centred on Wilmington, NC.
        env=(("PREDICTION_MARKETS_ENABLED", "true"), ("FINANCIAL_ENABLED", "true"), ("CROWDTHREAT_ENABLED", "true"),
             ("FIMI_ENABLED", "true"), ("NUFORC_ENABLED", "true"), ("NEWS_ENABLED", "true"), ("TELEGRAM_OSINT_ENABLED", "true"),
             ("GT_ANALYTICS_ENABLED", "true"), ("SHADOWBROKER_ENABLE_LIVEUAMAP_SCRAPER", "true"), ("MESH_MQTT_ENABLED", "true"),
             ("APRS_IS_ENABLED", "true"), ("APRS_IS_LAT", WILMINGTON[0]), ("APRS_IS_LON", WILMINGTON[1]),
             ("OPENSKY_CLIENT_ID", ""), ("OPENSKY_CLIENT_SECRET", ""), ("SHODAN_API_KEY", ""), ("AIS_API_KEY", "")),
        secrets=("ADMIN_KEY", "OPENCLAW_HMAC_SECRET"),
        override={"backend": {"OPENCLAW_ACCESS_TIER": "full", "OPENCLAW_HMAC_SECRET": "${OPENCLAW_HMAC_SECRET}",
                              "SHODAN_API_KEY": "${SHODAN_API_KEY:-}"}},
        needs="Planes need a free OpenSky account; Shodan, ships (AIS) and others need your own keys: add them to "
              "the .env file in its folder, then restart it."),
}


def find(app_id: str) -> ComposeApp | None:
    return APPS.get(app_id)


def folder(app: ComposeApp, root: Path) -> Path:
    return root / app.id


def installed(app: ComposeApp, root: Path) -> bool:
    return (folder(app, root) / app.compose_file).exists()


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        if "=" in line and not line.lstrip().startswith("#"):
            name, _, value = line.partition("=")
            values[name.strip()] = value.strip()
    return values


def write_settings(app: ComposeApp, root: Path) -> None:
    """.env: what's there stays (the owner's keys), missing settings and secrets are added. nova.override.yml: Nova's."""
    where = folder(app, root)
    current = read_env(where / ".env")
    lines = [f"{name}={current.get(name, value)}" for name, value in app.env]
    lines += [f"{name}={current.get(name) or secrets.token_hex(32)}" for name in app.secrets]
    known = {name for name, _ in app.env} | set(app.secrets)
    lines += [f"{name}={value}" for name, value in current.items() if name not in known]
    (where / ".env").write_text("# Written by Nova; your own keys and changes here are kept.\n" + "\n".join(lines) + "\n",
                                encoding="utf-8")
    services = {service: {"environment": dict(values)} for service, values in app.override.items()}
    (where / "nova.override.yml").write_text(json.dumps({"services": services}, indent=2), encoding="utf-8")  # JSON is YAML


def _fetch(url: str, limit: int = MAX_ZIP_BYTES) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as response:
        return response.read(limit)


def latest_commit(app: ComposeApp, fetch: Callable[[str], bytes] = _fetch) -> dict[str, str]:
    """The newest commit on the app's branch: its id, date and first line (GitHub's public API, read-only)."""
    data = json.loads(fetch(f"https://api.github.com/repos/{app.repo}/commits/{app.branch}"))
    commit = data.get("commit", {})
    return {"sha": str(data.get("sha", ""))[:40], "date": str(commit.get("committer", {}).get("date", "")),
            "message": str(commit.get("message", "")).splitlines()[0][:200] if commit.get("message") else ""}


def install(app: ComposeApp, root: Path, fetch: Callable[[str], bytes] = _fetch) -> str:
    """Download (or update) the app's code from GitHub as a zip, keeping Nova's settings and the owner's keys."""
    where = folder(app, root)
    archive = zipfile.ZipFile(io.BytesIO(fetch(f"https://codeload.github.com/{app.repo}/zip/refs/heads/{app.branch}")))
    kept = {name: (where / name).read_bytes() for name in KEEP_ON_UPDATE if (where / name).exists()}
    where.mkdir(parents=True, exist_ok=True)
    base = where.resolve()
    for member in archive.infolist():
        relative = member.filename.split("/", 1)[1] if "/" in member.filename else ""
        if not relative:
            continue
        target = (where / relative).resolve()
        if base not in target.parents and target != base:  # a crafted zip can't write outside the app's folder
            raise ValueError(f"unsafe path in the download: {member.filename[:80]}")
        if member.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
    for name, data in kept.items():
        (where / name).write_bytes(data)
    write_settings(app, root)
    try:
        version = latest_commit(app, fetch)
    except (OSError, ValueError):
        version = {"sha": "", "date": "", "message": ""}
    version["installed"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (where / ".nova-version.json").write_text(json.dumps(version), encoding="utf-8")
    return f"{app.name} is downloaded ({app.licence})."


def version(app: ComposeApp, root: Path) -> dict[str, str]:
    try:
        return json.loads((folder(app, root) / ".nova-version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def compose_arguments(docker: str, app: ComposeApp, root: Path, *command: str) -> list[str]:
    where = folder(app, root)
    return [docker, "compose", "-p", f"nova-{app.id}", "--project-directory", str(where),
            "-f", str(where / app.compose_file), "-f", str(where / "nova.override.yml"), *command]


class Compose:
    """docker compose for the companion apps. run: subprocess.run (replaced in tests)."""

    def __init__(self, root: Path, locate: Callable[[], str | None], run: Callable[..., Any] = subprocess.run) -> None:
        self.root, self._locate, self._run = root, locate, run

    def _call(self, arguments: list[str], timeout: float) -> Any:
        flags = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform == "win32" else {}
        return self._run(arguments, capture_output=True, text=True, timeout=timeout, check=False, **flags)

    def status(self, app: ComposeApp) -> str:
        """running | stopped | absent (not downloaded) | "" (Docker isn't here)."""
        if not installed(app, self.root):
            return "absent"
        docker = self._locate()
        if docker is None:
            return ""
        try:
            answer = self._call([docker, "ps", "-a", "--filter", f"label=com.docker.compose.project=nova-{app.id}",
                                 "--format", "{{.State}}"], 15)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        states = answer.stdout.split() if answer.returncode == 0 else []
        return "running" if "running" in states else "stopped"

    def start(self, app: ComposeApp) -> str:
        docker = self._locate()
        if docker is None:
            raise RuntimeError("Docker Desktop isn't installed")
        first = self.status(app) == "stopped" and app.build
        answer = self._call(compose_arguments(docker, app, self.root, "up", "-d", *(["--build"] if first else [])), 3600)
        if answer.returncode != 0:
            lines = (answer.stderr or answer.stdout or "").strip().splitlines()
            raise RuntimeError((lines[-1] if lines else "docker compose said no")[:240])
        return f"{app.name} is starting at {app.open_url} (the first start takes a few minutes)."

    def stop(self, app: ComposeApp) -> str:
        docker = self._locate()
        if docker is None or self.status(app) != "running":
            return f"{app.name} isn't running."
        answer = self._call(compose_arguments(docker, app, self.root, "stop"), 300)
        if answer.returncode != 0:
            raise RuntimeError((answer.stderr or "docker compose said no").strip()[:240])
        return f"Stopped {app.name}. Its data stays for next time."


# ---------- Shadowbroker's agent channel (OpenClaw protocol): Nova asks it things and drives its map ----------

CHANNEL_PATH = "/api/ai/channel/command"
CHANNEL_URL = "http://127.0.0.1:8000" + CHANNEL_PATH


def signed_headers(secret: str, body: bytes, now: float | None = None) -> dict[str, str]:
    """HMAC-SHA256(secret, METHOD|path|timestamp|nonce|sha256(body)), as Shadowbroker's backend checks it."""
    stamp, nonce = str(int(now if now is not None else time.time())), secrets.token_hex(16)
    message = f"POST|{CHANNEL_PATH}|{stamp}|{nonce}|{hashlib.sha256(body).hexdigest()}"
    return {"X-SB-Timestamp": stamp, "X-SB-Nonce": nonce, "Content-Type": "application/json",
            "X-SB-Signature": hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()}


def shadowbroker_command(root: Path, command: str, args: dict[str, Any], opener: Callable[..., Any] = urlopen) -> str:
    secret = read_env(folder(APPS["shadowbroker"], root) / ".env").get("OPENCLAW_HMAC_SECRET", "")
    if not secret:
        raise RuntimeError("Shadowbroker isn't set up yet (Advance mode → Shadowbroker)")
    body = json.dumps({"cmd": command, "args": args}).encode()
    with opener(Request(CHANNEL_URL, data=body, headers=signed_headers(secret, body), method="POST"), timeout=40) as response:
        return response.read(200_000).decode("utf-8", "replace")

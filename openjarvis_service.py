"""OpenJarvis (github.com/open-jarvis/OpenJarvis, Apache-2.0) as a service under Nova: pinned, locked down, local.

Checked at 1.0.4 on 2026-12-12, which is why this module exists instead of its install script:
- its PostHog analytics are ON by default and send to the OpenJarvis team about 30 s after a chat, and only the config
  file can turn them off (no environment switch);
- `jarvis serve` probes NVIDIA's cloud (integrate.api.nvidia.com) at every start, while looking for engines;
- every CLI command asks PyPI for a newer version;
- its bundled web page carries their leaderboard (a Supabase project) and browser-side PostHog.
So Nova installs the exact 1.0.4 wheel (checked against its hash) into its own Python 3.13 venv, deletes the web page,
rewrites the config on every start (analytics off, no [mining] section) and starts the server with the update check
off, the NVIDIA probe pointed at a closed port on this PC, and an API key. It listens on this PC or Tailscale only.
Nova talks to it through the Custom brain (OpenAI format). Verified: on those settings a chat sends nothing out.
"""
from __future__ import annotations

import atexit
import hashlib
import ipaddress
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

import secret_store
from data_folder import data_dir

PIN_VERSION = "1.0.4"
PIN_WHEEL = f"openjarvis-{PIN_VERSION}-py3-none-any.whl"
PIN_WHEEL_SHA256 = "bab990d3c52187e99c465ca2a483001dd6a36cb4232b8e8dcc3f307ac85fc82f"
DEFAULT_PORT = 8786            # 8000 is Edge0's
KEY_NAME = "openjarvis_api_key"
CLOSED_LOCAL_URL = "http://127.0.0.1:9"   # the discard port: nothing listens, so the NVIDIA probe fails at once
TAILSCALE_NETWORKS = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
FORCED_CONFIG = """# Written by Nova on every start; edits here are replaced.
[analytics]
enabled = false

[engine]
default = "ollama"
"""
# Settings the service must not inherit from the PC: they could turn the checks above back on, point it elsewhere, or
# load Nova's own Python (3.14) into its 3.13.
INHERITED_PREFIXES = ("OPENJARVIS_", "NIM_", "OLLAMA_", "PYTHON", "VIRTUAL_ENV", "PIP_")
LOCAL_OLLAMA = "http://127.0.0.1:11434"
# Libraries it pulls in that report usage by themselves (Hugging Face, chromadb) and the general opt-out.
QUIET_LIBRARIES = {"HF_HUB_DISABLE_TELEMETRY": "1", "ANONYMIZED_TELEMETRY": "False", "DO_NOT_TRACK": "1"}
PIP_QUIET = ("--isolated", "--disable-pip-version-check")
INSTALL_TIMEOUT = 1800
READY_TIMEOUT = 2.0

Progress = Callable[[str], None]


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def venv(self) -> Path:
        return self.root / "venv"

    @property
    def home(self) -> Path:
        return self.root / "home"

    @property
    def config(self) -> Path:
        return self.home / "config.toml"

    @property
    def downloads(self) -> Path:
        return self.root / "downloads"

    @property
    def log(self) -> Path:
        return self.root / "service.log"

    @property
    def marker(self) -> Path:
        return self.root / "installed.json"

    def python(self, platform: str = sys.platform) -> Path:
        return self.venv / ("Scripts/python.exe" if platform == "win32" else "bin/python")

    def jarvis(self, platform: str = sys.platform) -> Path:
        return self.venv / ("Scripts/jarvis.exe" if platform == "win32" else "bin/jarvis")


def default_paths() -> Paths:
    return Paths(data_dir() / "openjarvis")


def installed_version(paths: Paths) -> str:
    try:
        return str(json.loads(paths.marker.read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def is_installed(paths: Paths, platform: str = sys.platform) -> bool:
    return installed_version(paths) == PIN_VERSION and paths.jarvis(platform).is_file()


# ---------- install ----------

def find_python313(which: Callable[[str], str | None] = shutil.which, platform: str = sys.platform) -> list[str] | None:
    """OpenJarvis needs Python 3.10–3.13 and Nova runs on 3.14, so the service gets its own 3.13."""
    if platform == "win32" and which("py"):
        return ["py", "-3.13"]
    found = which("python3.13")
    return [found] if found else None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def strip_web_page(paths: Paths) -> int:
    """Delete the bundled web page (leaderboard, browser analytics); the server then answers its API only."""
    removed = 0
    for static in paths.venv.glob("**/site-packages/openjarvis/server/static"):
        shutil.rmtree(static)
        removed += 1
    return removed


def _run(arguments: list[str], progress: Progress, what: str, run: Callable[..., Any]) -> None:
    progress(what)
    try:
        result = run(arguments, capture_output=True, text=True, timeout=INSTALL_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{what} took longer than {INSTALL_TIMEOUT // 60} minutes") from None
    if result.returncode != 0:
        lines = (result.stderr or result.stdout or "").strip().splitlines()
        raise RuntimeError(lines[-1][:200] if lines else f"{what} stopped with code {result.returncode}")


def install(progress: Progress, paths: Paths | None = None, run: Callable[..., Any] = subprocess.run,
            base_python: list[str] | None = None, platform: str = sys.platform) -> None:
    paths = paths or default_paths()
    base_python = base_python or find_python313(platform=platform)
    if not base_python:
        raise RuntimeError("OpenJarvis needs Python 3.13: install it from python.org, then try again")
    paths.root.mkdir(parents=True, exist_ok=True)
    _run([*base_python, "-m", "venv", str(paths.venv)], progress, "Making its own Python 3.13", run)
    python = str(paths.python(platform))
    _run([python, "-m", "pip", *PIP_QUIET, "download", "--no-deps", "--only-binary=:all:", f"openjarvis=={PIN_VERSION}",
          "-d", str(paths.downloads)], progress, f"Downloading OpenJarvis {PIN_VERSION}", run)
    wheel = paths.downloads / PIN_WHEEL
    if not wheel.is_file() or file_sha256(wheel) != PIN_WHEEL_SHA256:
        raise RuntimeError(f"the OpenJarvis {PIN_VERSION} download doesn't match the checked one, so it wasn't installed")
    _run([python, "-m", "pip", *PIP_QUIET, "install", f"{wheel}[server]"], progress, "Installing OpenJarvis", run)
    strip_web_page(paths)
    paths.marker.write_text(json.dumps({"version": PIN_VERSION, "wheel_sha256": PIN_WHEEL_SHA256}), encoding="utf-8")
    progress(f"OpenJarvis {PIN_VERSION} is installed")


def remove(paths: Paths | None = None) -> None:
    """Stop the service first: on Windows its files can't be deleted while it runs. The key goes only once they are."""
    paths = paths or default_paths()
    if paths.root.exists():
        shutil.rmtree(paths.root)
    secret_store.forget(KEY_NAME)


# ---------- running it ----------

def bind_allowed(host: str) -> bool:
    """This PC or the owner's Tailscale network only; never the home network or the internet. Names aren't taken
    ("localhost" included, which the hosts file can redirect)."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or any(address in network for network in TAILSCALE_NETWORKS)


def tailscale_addresses(run: Callable[..., Any] = subprocess.run) -> set[str]:
    """This PC's own Tailscale addresses: 100.64.0.0/10 is also what ISPs and phone tethering hand out."""
    try:
        result = run(["tailscale", "ip"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {line.strip() for line in (result.stdout or "").splitlines() if line.strip()} if result.returncode == 0 else set()


def api_key(load: Callable[[str], str | None] = secret_store.load,
            save: Callable[[str, str], None] = secret_store.save) -> str:
    key = load(KEY_NAME)
    if not key:
        key = secrets.token_urlsafe(32)
        save(KEY_NAME, key)
    return key


def write_config(paths: Paths) -> None:
    paths.home.mkdir(parents=True, exist_ok=True)
    paths.config.write_text(FORCED_CONFIG, encoding="utf-8")


def service_env(base: Mapping[str, str], paths: Paths, key: str) -> dict[str, str]:
    env = {name: value for name, value in base.items() if not name.upper().startswith(INHERITED_PREFIXES)}
    env.update({
        "OPENJARVIS_HOME": str(paths.home),
        "OPENJARVIS_CONFIG": str(paths.config),
        "OPENJARVIS_NO_UPDATE_CHECK": "1",
        "OPENJARVIS_API_KEY": key,
        "NIM_HOST": CLOSED_LOCAL_URL,
        "OLLAMA_HOST": LOCAL_OLLAMA,
        **QUIET_LIBRARIES,
    })
    return env


def serve_command(paths: Paths, host: str, port: int, platform: str = sys.platform) -> list[str]:
    return [str(paths.jarvis(platform)), "serve", "--host", host, "--port", str(port), "--engine", "ollama"]


def base_url(host: str, port: int) -> str:
    shown = f"[{host}]" if ":" in host else host
    return f"http://{shown}:{port}/v1"


class Service:
    def __init__(self, paths: Paths | None = None, popen: Callable[..., Any] = subprocess.Popen,
                 environ: Mapping[str, str] | None = None, key: Callable[[], str] = api_key,
                 on_exit: Callable[[Callable[[], None]], Any] = atexit.register,
                 tailscale: Callable[[], set[str]] = tailscale_addresses) -> None:
        self.paths = paths or default_paths()
        self._popen = popen
        self._environ = environ
        self._key = key
        self._process: Any = None
        self._lock = threading.Lock()
        self._cached_key = ""
        self._on_exit = on_exit
        self._tailscale = tailscale
        self._stops_with_nova = False
        self.host = "127.0.0.1"
        self.port = DEFAULT_PORT

    def key(self) -> str:
        """One key per service, read once: two threads asking at once can't make two."""
        with self._lock:
            if not self._cached_key:
                self._cached_key = self._key()
            return self._cached_key

    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> None:
        if not bind_allowed(host):
            raise ValueError(f"OpenJarvis listens on this PC or Tailscale only, not {host}")
        if not ipaddress.ip_address(host).is_loopback and host not in self._tailscale():
            raise ValueError(f"{host} isn't one of this PC's Tailscale addresses")
        if not 1024 <= port <= 65535:
            raise ValueError(f"port {port} isn't usable")
        if not is_installed(self.paths):
            raise RuntimeError(f"OpenJarvis {PIN_VERSION} isn't installed")
        if self.running():
            if (host, port) != (self.host, self.port):
                raise RuntimeError(f"OpenJarvis is already running on {self.host}:{self.port}; stop it first")
            return
        strip_web_page(self.paths)   # again, in case a repair or pip put it back
        write_config(self.paths)
        environ = dict(self._environ) if self._environ is not None else dict(os.environ)
        self.host, self.port = host, port
        quiet = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform == "win32" else {}
        with self.paths.log.open("ab") as log:
            self._process = self._popen(serve_command(self.paths, host, port),
                                        env=service_env(environ, self.paths, self.key()), cwd=str(self.paths.home),
                                        stdout=log, stderr=subprocess.STDOUT, **quiet)
        if not self._stops_with_nova:
            self._on_exit(self.stop)
            self._stops_with_nova = True

    def stop(self, run: Callable[..., Any] = subprocess.run, platform: str = sys.platform) -> None:
        if self.running():
            if platform == "win32":
                # jarvis.exe and the venv's python.exe are launchers that start the real server as a child, and
                # terminate() would stop only the launcher, leaving the server on the port with the key.
                run(["taskkill", "/T", "/F", "/PID", str(self._process.pid)], capture_output=True, check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=10)
        self._process = None

    def ready(self, opener: Callable[..., Any] | None = None) -> bool:
        """Only once our own process is up (else whatever holds the port would get the key), and never via a proxy."""
        if not self.running():
            return False
        request = Request(base_url(self.host, self.port) + "/models", headers={"Authorization": f"Bearer {self.key()}"})
        try:
            with (opener or build_opener(ProxyHandler({})).open)(request, timeout=READY_TIMEOUT) as response:
                return response.status == 200
        except (URLError, OSError, ValueError):
            return False

    def brain(self) -> dict[str, str]:
        """What the Custom brain needs to talk to it."""
        return {"provider": "custom", "base_url": base_url(self.host, self.port), "api_key": self.key()}

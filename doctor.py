"""Nova's doctor: one line per part of the PC Nova depends on, shaped like `jarvis doctor` from OpenJarvis
(Apache-2.0, https://github.com/open-jarvis/OpenJarvis); our own implementation.

Nothing here turns on the camera or the mic: devices are counted, never opened.
Run it alone with `python doctor.py`, or from Settings in the HUD.
"""
from __future__ import annotations

import importlib.util
import json
import platform
import shutil
import socket
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.request import urlopen

OK, WARN, FAIL = "ok", "warn", "fail"
MARKS = {OK: "[ ok ]", WARN: "[warn]", FAIL: "[FAIL]"}
DISK_FAIL_GB = 2.0    # below this, saves and model downloads start failing
DISK_WARN_GB = 10.0   # one more model would not fit
OLLAMA_TIMEOUT = 4


@dataclass(frozen=True)
class Finding:
    part: str
    state: str
    detail: str

    def line(self) -> str:
        return f"{MARKS[self.state]} {self.part:<8} {self.detail}"


Probe = Callable[[], Finding]


def run(probes: Iterable[tuple[str, Probe]]) -> list[Finding]:
    """Every probe, in order; a probe that crashes is a failure of its part, never of the doctor."""
    findings = []
    for part, probe in probes:
        try:
            findings.append(probe())
        except Exception as exc:
            findings.append(Finding(part, FAIL, f"check crashed: {exc}"))
    return findings


def _get_json(url: str) -> Any:
    with urlopen(url, timeout=OLLAMA_TIMEOUT) as response:
        return json.loads(response.read(2_000_000))


def brain(base_url: str, get: Callable[[str], Any] = _get_json) -> Finding:
    try:
        version = get(f"{base_url.rstrip('/')}/api/version").get("version", "?")
    except (OSError, ValueError, AttributeError):
        return Finding("brain", FAIL, f"Ollama isn't answering at {base_url}: start Ollama")
    return Finding("brain", OK, f"Ollama {version} at {base_url}")


def models(base_url: str, wanted: str, get: Callable[[str], Any] = _get_json) -> Finding:
    try:
        listed = get(f"{base_url.rstrip('/')}/api/tags").get("models") or []
    except (OSError, ValueError, AttributeError):
        return Finding("models", FAIL, "can't list models while Ollama is down")
    names = {str(item.get("name", "")) for item in listed if isinstance(item, dict)}
    if not names:
        return Finding("models", FAIL, "no models installed")
    if wanted and wanted not in names:
        return Finding("models", WARN, f"{wanted} isn't installed ({len(names)} others are)")
    return Finding("models", OK, f"{wanted or 'auto'} ready, {len(names)} installed")


def _installed(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def _sound_devices() -> list[dict[str, Any]]:
    import sounddevice
    return list(sounddevice.query_devices())


def mic(installed: Callable[[str], bool] = _installed, devices: Callable[[], list[dict[str, Any]]] | None = None) -> Finding:
    if not installed("sounddevice"):
        return Finding("mic", FAIL, "sound support (sounddevice) is missing")
    if devices is None:
        devices = _sound_devices
    try:
        found = devices()
    except OSError as exc:  # sounddevice is there but the PortAudio driver under it isn't
        return Finding("mic", FAIL, f"sound driver missing ({exc})")
    inputs = [device for device in found if int(device.get("max_input_channels", 0)) > 0]
    if not inputs:
        return Finding("mic", FAIL, "no microphone found")
    return Finding("mic", OK, f"{len(inputs)} input{'s' if len(inputs) != 1 else ''}, e.g. {str(inputs[0].get('name', '?'))[:40]}")


def camera(installed: Callable[[str], bool] = _installed, in_use: bool = False) -> Finding:
    if not installed("cv2"):
        return Finding("camera", WARN, "camera support (OpenCV) is missing: gestures and Iris can't see")
    if in_use:
        return Finding("camera", OK, "in use by gestures right now")
    return Finding("camera", OK, "support installed (not opened, so the light stays off)")


def helper(os_name: str = sys.platform, installed: Callable[[str], bool] = _installed) -> Finding:
    if os_name != "win32":
        return Finding("helper", WARN, "the screen helper is Windows only for now")
    if not installed("pywinauto"):
        return Finding("helper", FAIL, "pywinauto is missing: Nova can't read or drive apps")
    return Finding("helper", OK, "UI Automation ready")


def disk(folder: Path, usage: Callable[[Path], Any] = shutil.disk_usage) -> Finding:
    probe = folder
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    free_gb = usage(probe).free / 1024 ** 3
    if free_gb < DISK_FAIL_GB:
        return Finding("disk", FAIL, f"{free_gb:.1f} GB free: saves and downloads will fail")
    if free_gb < DISK_WARN_GB:
        return Finding("disk", WARN, f"{free_gb:.1f} GB free: another model may not fit")
    return Finding("disk", OK, f"{free_gb:.0f} GB free")


VAULT_WARN_HOURS = 48  # a daily backup that hasn't happened for two days


def vault(folder: Path, now: float | None = None) -> Finding:
    import time

    from nosa_vault import backups
    found = backups(folder)
    if not found:
        return Finding("vault", WARN, "no backup yet: Settings > Vault > Back up now")
    hours = ((now or time.time()) - found[0].stat().st_mtime) / 3600
    if hours > VAULT_WARN_HOURS:
        return Finding("vault", WARN, f"last backup {hours / 24:.0f} days ago: is the Vault's folder reachable?")
    return Finding("vault", OK, f"last backup {hours:.0f} h ago, {len(found)} kept")


Port = tuple[str, str, int, bool]  # name, host, port, Nova is serving it now


def _listening(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        connection.settimeout(0.3)
        return connection.connect_ex((host, port)) == 0


def ports(expected: list[Port], listening: Callable[[str, int], bool] = _listening) -> Finding:
    """A port Nova serves must answer; a port Nova isn't using that something else answers on is taken."""
    down = [f"{name} {port}" for name, host, port, ours in expected if ours and not listening(host, port)]
    taken = [f"{name} {port}" for name, host, port, ours in expected if not ours and listening(host, port)]
    if down:
        return Finding("ports", FAIL, "not answering: " + ", ".join(down))
    if taken:
        return Finding("ports", WARN, "used by another program: " + ", ".join(taken))
    return Finding("ports", OK, ", ".join(f"{name} {port}" for name, _, port, _ in expected) or "none to check")


def versions(nova: str, base_url: str, get: Callable[[str], Any] = _get_json) -> Finding:
    try:
        ollama = get(f"{base_url.rstrip('/')}/api/version").get("version", "?")
    except (OSError, ValueError, AttributeError):
        ollama = "not running"
    return Finding("versions", OK, f"Nova {nova}, Python {platform.python_version()}, "
                                    f"{platform.system()} {platform.release()}, Ollama {ollama}")


def standard_probes(base_url: str, model: str, data_dir: Path, nova_version: str,
                    expected_ports: list[Port], camera_in_use: bool = False,
                    online: Probe | None = None, vault_folder: Path | None = None) -> list[tuple[str, Probe]]:
    probes: list[tuple[str, Probe]] = [
        ("brain", lambda: brain(base_url)),
        ("models", lambda: models(base_url, model)),
    ]
    if online is not None:
        probes.append(("online", online))
    probes += [
        ("mic", mic),
        ("camera", lambda: camera(in_use=camera_in_use)),
        ("helper", helper),
        ("disk", lambda: disk(data_dir)),
        *([("vault", lambda: vault(vault_folder))] if vault_folder is not None else []),
        ("ports", lambda: ports(expected_ports)),
        ("versions", lambda: versions(nova_version, base_url)),
    ]
    return probes


def report(findings: list[Finding]) -> str:
    problems = sum(finding.state != OK for finding in findings)
    summary = "All green." if not problems else f"{problems} part{'s' if problems != 1 else ''} need a look."
    return "\n".join([finding.line() for finding in findings] + [summary])


def startup_notice(findings: list[Finding]) -> str | None:
    """What the quiet check at start says when a part fails; warnings wait for the owner to open Doctor."""
    failed = [finding for finding in findings if finding.state == FAIL]
    if not failed:
        return None
    more = f" (+{len(failed) - 1} more)" if len(failed) > 1 else ""
    return f"Doctor: {failed[0].part}: {failed[0].detail}{more}. Settings has the full list."


def main() -> int:
    import os

    from agent import local_base_url
    from build_info import VERSION
    from creative_mode import PREFERRED_PORT as CREATIVE_PORT
    from phone_bridge import PORT as PHONE_PORT
    from ui_server import PREFERRED_PORT as HUD_PORT

    base_url = local_base_url()
    folder = Path(os.environ.get("ALFRED_DATA_DIR") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Alfred" / "DesktopData")
    loopback = "127.0.0.1"
    expected = [("HUD", loopback, HUD_PORT, False), ("phone", loopback, PHONE_PORT, False),
                ("creative", loopback, CREATIVE_PORT, False)]
    findings = run(standard_probes(base_url, os.environ.get("NOVA_MODEL", ""), folder, VERSION, expected))
    print(report(findings))
    return 1 if any(finding.state == FAIL for finding in findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())

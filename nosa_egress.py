"""NOSA's network allow list for the live Nova (auto mode): a small proxy on this PC that lets Nova reach only the
hosts on the list and writes every refusal to <data folder>/egress.log, which the health watch treats as a reason to
roll the newest change back and pause auto mode.

- The list is <vault>/auto/allowed_hosts.txt, one host per line ("# " comments allowed). An entry covers its
  subdomains ("googleapis.com" lets "www.googleapis.com" through). It lives in the Vault, outside every checkout, so
  no change Nova makes can add to it. The first run seeds it with the hosts Nova's code already names
  (`python nosa_egress.py seed <live checkout> <vault>`); read it once, take out what you don't want.
- Nova goes through it because NOSA starts her with HTTP_PROXY/HTTPS_PROXY pointing here (local addresses go direct).
  That covers Nova's Python requests; a program that ignores proxy settings goes around it, which only the firewall
  rule (scripts/nosa_egress_firewall.ps1, run once as admin) closes.
- The new-hosts judge rejects a change whose added lines name a host that isn't on the list, before it goes in.

    python nosa_egress.py seed <live checkout> <vault>
    python nosa_egress.py serve <vault> <data folder> [--port 8899]
"""
from __future__ import annotations

import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path

PORT = 8899
ALLOWED_FILE = "auto/allowed_hosts.txt"
LOCAL = ("localhost", "127.0.0.1", "::1")
HOST_IN_TEXT = re.compile(r"(?:https?|wss?)://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
NOT_REAL = re.compile(r"(^|\.)(example\.(com|org|net)|invalid|test|local|localhost)$|^[\d.]+$")  # placeholders, IPs
SCANNED = ("*.py", "*.js", "*.mjs", "*.html", "*.json")
SKIPPED_FOLDERS = {".git", "node_modules", ".venv", "tests", "__pycache__"}
REQUEST_LINE_LIMIT = 8192


def hosts_in(text: str) -> set[str]:
    return {host.lower() for host in HOST_IN_TEXT.findall(text) if not NOT_REAL.search(host.lower())}


def code_hosts(checkout: Path) -> set[str]:
    found: set[str] = set()
    for pattern in SCANNED:
        for path in checkout.rglob(pattern):
            if SKIPPED_FOLDERS & set(path.relative_to(checkout).parts):
                continue
            try:
                found |= hosts_in(path.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return {host for host in found if host not in LOCAL}


def load_allowed(vault: Path) -> set[str]:
    try:
        lines = (vault / ALLOWED_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()
    return {line.strip().lower() for line in lines if line.strip() and not line.lstrip().startswith("#")}


def seed(checkout: Path, vault: Path) -> int:
    """Writes the allow list from the code's hosts, only when there's none yet. Returns how many hosts it holds."""
    path = vault / ALLOWED_FILE
    if path.exists():
        return len(load_allowed(vault))
    hosts = sorted(code_hosts(checkout))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Hosts the live Nova may reach (subdomains included). Seeded from the code; edit freely.\n"
                    + "\n".join(hosts) + "\n", encoding="utf-8")
    return len(hosts)


def allowed(host: str, allow_list: set[str]) -> bool:
    host = host.lower().rstrip(".")
    return host in LOCAL or any(host == entry or host.endswith("." + entry) for entry in allow_list)


def new_hosts(added_text: str, allow_list: set[str]) -> list[str]:
    return sorted(host for host in hosts_in(added_text) if not allowed(host, allow_list))


def added_lines(diff: str) -> str:
    return "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))


def new_hosts_judge(vault: Path):  # noqa: ANN201 - a nosa_judges.Judge
    """Rejects a change whose added lines name a host the allow list doesn't cover."""
    import subprocess

    def judge(folder: Path, changed: list[str]) -> tuple[bool, str]:
        diff = subprocess.run(["git", "-C", str(folder), "diff", "--cached"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stdout
        found = new_hosts(added_lines(diff), load_allowed(vault))
        return (not found, "no new hosts" if not found else f"adds hosts off the allow list: {', '.join(found[:5])}")
    return judge


# ---------- the proxy ----------

def target_of(request_line: str) -> tuple[str, int, bool] | None:
    """(host, port, is CONNECT) from 'CONNECT host:443 HTTP/1.1' or 'GET http://host[:port]/path HTTP/1.1'."""
    parts = request_line.split()
    if len(parts) != 3:
        return None
    method, target = parts[0].upper(), parts[1]
    if method == "CONNECT":
        host, _, port = target.rpartition(":")
        return (host.strip("[]"), int(port), True) if port.isdigit() and host else None
    match = re.match(r"http://(\[[^\]]+\]|[^/:]+)(?::(\d+))?", target, re.IGNORECASE)
    return (match.group(1).strip("[]"), int(match.group(2) or 80), False) if match else None


class EgressProxy:
    def __init__(self, vault: Path, data_dir: Path, clock=datetime.now) -> None:  # noqa: ANN001
        self.vault, self.log_path, self.clock = vault, data_dir / "egress.log", clock

    def refuse(self, host: str) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as log:
            log.write(f"{self.clock().isoformat(timespec='seconds')} refused {host}\n")

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await reader.readuntil(b"\r\n\r\n")
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
            writer.close()
            return
        found = target_of(head.split(b"\r\n", 1)[0].decode("latin-1")[:REQUEST_LINE_LIMIT])
        if not found:
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        host, port, tunnel = found
        if not allowed(host, load_allowed(self.vault)):  # read each time: an edit counts at once
            self.refuse(host)
            writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nX-Nova-Egress: not on the allow list\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        try:
            upstream_reader, upstream_writer = await asyncio.open_connection(host, port)
        except OSError:
            writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        if tunnel:
            writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        else:
            upstream_writer.write(head)
        await asyncio.gather(self._pipe(reader, upstream_writer), self._pipe(upstream_reader, writer))

    @staticmethod
    async def _pipe(source: asyncio.StreamReader, target: asyncio.StreamWriter) -> None:
        try:
            while data := await source.read(65536):
                target.write(data)
                await target.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            target.close()

    async def serve(self, port: int = PORT) -> asyncio.base_events.Server:
        return await asyncio.start_server(self.handle, "127.0.0.1", port)


def proxy_environment(port: int = PORT) -> dict[str, str]:
    """What the live Nova is started with so her web requests go through the allow list."""
    address = f"http://127.0.0.1:{port}"
    local = ",".join(LOCAL)
    return {"HTTP_PROXY": address, "HTTPS_PROXY": address, "http_proxy": address, "https_proxy": address,
            "NO_PROXY": local, "no_proxy": local}


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - serve runs until stopped
    args = sys.argv[1:] if argv is None else argv
    if len(args) == 3 and args[0] == "seed":
        print(f"Allow list: {seed(Path(args[1]), Path(args[2]))} hosts in {Path(args[2]) / ALLOWED_FILE}.")
        return 0
    if len(args) in (3, 5) and args[0] == "serve":
        port = int(args[4]) if len(args) == 5 and args[3] == "--port" else PORT
        proxy = EgressProxy(Path(args[1]), Path(args[2]))

        async def forever() -> None:
            server = await proxy.serve(port)
            async with server:
                await server.serve_forever()
        asyncio.run(forever())
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

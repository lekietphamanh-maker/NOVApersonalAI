"""Runs the live Nova for auto mode: the network allow list (nosa_egress) and Nova from the live checkout, with her
web requests sent through the list. NOSA asks for a restart by leaving a RESTART file in <vault>/auto (after a change
goes in or comes out); this picks it up within seconds. If Nova crashes she is started again, at most
CRASH_RESTARTS times an hour; closing Nova yourself ends this too.

    python nosa_live.py <live checkout> <vault> [--python C:\\NovaLivePython\\python.exe] [--port 8899]
"""
from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import nosa_egress
from data_folder import data_dir
from nosa_auto import FOLDER, note_alert

RESTART_FILE = "RESTART"
CRASH_RESTARTS = 5
POLL_SECONDS = 5


def request_restart(vault: Path) -> None:
    (vault / FOLDER).mkdir(parents=True, exist_ok=True)
    (vault / FOLDER / RESTART_FILE).write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")


def nova_environment(data: Path, port: int) -> dict[str, str]:
    return {**os.environ, **nosa_egress.proxy_environment(port), "ALFRED_DATA_DIR": str(data)}


class Supervisor:
    def __init__(self, live: Path, vault: Path, data: Path, python: str, port: int,
                 popen: Callable[..., Any] = subprocess.Popen, clock: Callable[[], datetime] = datetime.now) -> None:
        self.live, self.vault, self.data, self.python, self.port = live, vault, data, python, port
        self.popen, self.clock = popen, clock
        self.process: Any = None
        self.crashes: list[datetime] = []

    def start_nova(self) -> None:
        self.process = self.popen([self.python, str(self.live / "dashboard.py")], cwd=str(self.live),
                                  env=nova_environment(self.data, self.port))

    def stop_nova(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.process.kill()

    def step(self) -> bool:
        """One look. False when it's time to stop (Nova closed by the owner, or crashing over and over)."""
        restart = self.vault / FOLDER / RESTART_FILE
        if restart.exists():
            restart.unlink(missing_ok=True)
            self.stop_nova()
            self.start_nova()
            return True
        code = self.process.poll() if self.process is not None else 0
        if code is None:
            return True
        if code == 0:
            return False
        now = self.clock()
        self.crashes = [when for when in self.crashes if now - when < timedelta(hours=1)] + [now]
        if len(self.crashes) > CRASH_RESTARTS:
            note_alert(self.vault, f"Nova crashed {len(self.crashes)} times in an hour; not starting her again.", now)
            return False
        self.start_nova()
        return True


def run_proxy(vault: Path, data: Path, port: int) -> None:
    async def forever() -> None:
        server = await nosa_egress.EgressProxy(vault, data).serve(port)
        async with server:
            await server.serve_forever()
    threading.Thread(target=lambda: asyncio.run(forever()), name="NosaEgress", daemon=True).start()


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - runs until Nova closes
    parser = argparse.ArgumentParser(description="The live Nova behind the allow list.")
    parser.add_argument("live", type=Path)
    parser.add_argument("vault", type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--port", type=int, default=nosa_egress.PORT)
    options = parser.parse_args(argv)
    live, vault, data = options.live.resolve(), options.vault.resolve(), data_dir()
    print(f"Allow list: {nosa_egress.seed(live, vault)} hosts.")
    run_proxy(vault, data, options.port)
    supervisor = Supervisor(live, vault, data, options.python, options.port)
    supervisor.start_nova()
    while supervisor.step():
        time.sleep(POLL_SECONDS)
    supervisor.stop_nova()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

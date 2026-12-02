"""Claude-BugHunter wired into Nova: the owner installs the safe web-app skill set (regular) or the full arsenal
(Advance mode), Nova copies the chosen skills into Claude Code's skills folder, and Shannon's deep hunt runs the
bundle's engine. A mixin for AlfredApp; the work is in bughunter.py.

Rules kept: the full arsenal (enterprise chains, people-OSINT) needs a one-time authorization confirmation, and the
bundle's own default-deny scope allowlist stays in force; an active hunt off this machine is refused without it.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import bughunter
import secret_store

HACKERONE_TOKEN = "hackerone_token"


class BugHunterActions:
    settings: dict[str, Any]

    def _bughunter_root(self) -> Path:
        return self._data_folder() / "bughunter"

    def _skills_home(self) -> Path:
        return Path.home() / ".claude" / "skills"

    def _bughunter_state(self) -> dict[str, Any]:
        current = bughunter.state(self._bughunter_root(), self._skills_home())
        return {"installed": current.installed, "tier": current.tier, "skills": current.skills,
                "version": current.version, "authorized": current.authorized,
                "hackerone": bool(secret_store.load(HACKERONE_TOKEN))}

    def _act_bughunter_state(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, **self._bughunter_state()}

    def _act_bughunter_install(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """Download Claude-BugHunter (MIT) and install the chosen tier into Claude Code. "full" needs the owner's
        one-time authorization confirmation first, because it carries the attack-other-orgs chains and OSINT."""
        tier = "full" if args.get("full") else "web"
        if tier == "full" and not args.get("confirmed"):
            return {"ok": False, "confirm": "Install the full BugHunter arsenal?",
                    "text": "This adds the enterprise attack chains (M365/Entra, Okta, vCenter, VPN appliances) and "
                            "people/company OSINT to Nova's Claude Code. These are for red-team work you are authorized "
                            "to do: the bundle only ever acts inside a scope allowlist you set, and Nova asks you to "
                            "confirm a target is in scope before any active run off this machine.\n\nBy continuing you "
                            "confirm you have written authorization for the targets you will test. Nova downloads the "
                            "bundle from github.com/elementalsouls/Claude-BugHunter (MIT)."}

        def work() -> None:
            try:
                bughunter.install(tier, self._bughunter_root(), self._skills_home())
                if tier == "full":
                    bughunter.authorize(self._bughunter_root(), True)
                self._toast(f"BugHunter {tier} skills are installed for Nova's Claude Code.", "ok")
            except Exception as exc:
                self._toast(f"BugHunter: {exc}", "warn")
            self._update(bughunter=self._bughunter_state())
        threading.Thread(target=work, name="NovaBugHunter", daemon=True).start()
        return None

    def _act_bughunter_remove(self, _args: dict[str, Any]) -> dict[str, Any]:
        bughunter.remove(self._bughunter_root(), self._skills_home())
        return {"ok": True, **self._bughunter_state()}

    def _act_bughunter_hackerone(self, args: dict[str, Any]) -> dict[str, Any]:
        """Store the owner's HackerOne API token (read-only use) and register the bundle's MCP with Claude Code."""
        token = " ".join(str(args.get("token") or "").split())
        if not token:
            secret_store.forget(HACKERONE_TOKEN)
            return {"ok": True, **self._bughunter_state()}
        secret_store.save(HACKERONE_TOKEN, token)
        import claude_code
        command = claude_code.find()
        if command:
            import subprocess
            try:
                subprocess.run(bughunter.hackerone_add_command(self._bughunter_root(), command), timeout=30, check=False)
            except (OSError, subprocess.SubprocessError):
                pass
        return {"ok": True, **self._bughunter_state()}

    def _bughunter_deep_hunt(self, target: str, active: bool) -> str:
        """Shannon's deep hunt through the bundle's engine. recon + the arsenal map are deterministic and free; an
        active hunt (--hunt) is refused without the authorization confirmation."""
        root = self._bughunter_root()
        if not bughunter.state(root, self._skills_home()).installed:
            return "Install BugHunter first (Shannon → Deep hunt, or Advance mode)."
        if active and not bughunter.state(root, self._skills_home()).authorized:
            return "An active hunt needs the full arsenal and your authorization confirmation (Advance mode → BugHunter)."
        extra = [target] + (["--hunt"] if active else [])
        try:
            code, output = bughunter.run(root, "recon", extra, cwd=root, timeout=1800)
        except (RuntimeError, OSError) as exc:
            return f"Deep hunt couldn't run: {exc}"
        return output[-4000:] if code == 0 else f"Deep hunt stopped (code {code}):\n{output[-2000:]}"

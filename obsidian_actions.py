"""claude-obsidian and obsidian-skills wired into Nova: the owner installs the packs (both MIT) and Nova copies their
skills into Claude Code's skills folder, upgrading the second brain. A mixin for AlfredApp; the work is in obsidian_skills.py / skill_pack.py."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import obsidian_skills


class ObsidianActions:
    settings: dict[str, Any]

    def _obsidian_root(self) -> Path:
        return self._data_folder() / "obsidian-skills"

    def _obsidian_state(self) -> dict[str, Any]:
        return obsidian_skills.state(self._obsidian_root(), self._skills_home())

    def _act_obsidian_state(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, **self._obsidian_state()}

    def _act_obsidian_install(self, _args: dict[str, Any]) -> dict[str, Any] | None:
        """Download claude-obsidian and obsidian-skills (MIT) and install their skills into Nova's Claude Code.
        Runs on a thread."""
        def work() -> None:
            try:
                obsidian_skills.install(self._obsidian_root(), self._skills_home())
                self._toast("claude-obsidian and obsidian-skills are installed for Nova's Claude Code.", "ok")
            except Exception as exc:
                self._toast(f"claude-obsidian: {exc}", "warn")
            self._update(obsidian=self._obsidian_state())
        threading.Thread(target=work, name="NovaObsidian", daemon=True).start()
        return None

    def _act_obsidian_remove(self, _args: dict[str, Any]) -> dict[str, Any]:
        obsidian_skills.remove(self._obsidian_root(), self._skills_home())
        return {"ok": True, **self._obsidian_state()}

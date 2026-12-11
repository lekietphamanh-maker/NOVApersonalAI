"""The second brain, the library and the news desk in the HUD. A mixin for AlfredApp."""
from __future__ import annotations

import json
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import app_window
import library as library_store
import second_brain as brain
from agent import _http_json
from news_intel.config import NewsConfig
from news_intel.store import Store as NewsStore


class KnowledgeActions:
    # ---------- second brain: Obsidian notes of what you read and watch ----------

    def _vault_folder(self) -> Path:
        return Path(self.settings.get("second_brain_vault") or Path.home() / "Documents" / "Second Brain")

    def _vault(self) -> brain.Vault:
        return brain.Vault(self._vault_folder(), self.pc, shared=bool(self.settings.get("share_pcs")))

    def _brain_screen_text(self) -> str:
        from screen_reader import _accessible_text
        return _accessible_text()[0]  # UI Automation only: password fields and text boxes are skipped

    def _brain_summarize(self, prompt: str) -> str:
        from plain_text import without_emoji
        response = _http_json(f"{self.agent.base_url}/api/chat", {
            "model": self.agent.model, "stream": False, "keep_alive": "30m", "think": False,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"num_ctx": 8192, "num_predict": 900, "temperature": 0.2}}, timeout=300)
        return without_emoji(str(response.get("message", {}).get("content", "")))

    def _brain_extract(self, prompt: str, schema: dict) -> dict:
        response = _http_json(f"{self.agent.base_url}/api/chat", {
            "model": self.agent.model, "stream": False, "keep_alive": "30m", "think": False, "format": schema,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"num_ctx": 8192, "num_predict": 1200, "temperature": 0.1}}, timeout=300)
        try:
            return json.loads(str(response.get("message", {}).get("content", "")) or "{}")
        except ValueError:
            return {}

    def _act_second_brain_ingest(self, _args: dict[str, Any]) -> None:
        threading.Thread(target=lambda: self.events.put(("toast", (f"Second brain: {self.brain.ingest()}", "ok"))),
                         name="NovaSecondBrainIngest", daemon=True).start()

    def _brain_summary(self) -> dict[str, Any]:
        videos_ready = self.voice.whisper is not None  # set only when a Whisper model is installed
        return {"on": bool(self.settings.get("second_brain")), "running": self.brain.running, "status": self.brain.status,
                "last": self.brain.last_summary, "notes_today": self.brain.vault.notes_today(),
                "vault": str(self._vault_folder()), "videos": bool(self.settings.get("second_brain_videos", True)),
                "videos_ready": videos_ready, "exclude": self.settings.get("second_brain_exclude", brain.DEFAULT_EXCLUDE),
                "gathered": len(self.brain.moments)}

    def _apply_second_brain(self) -> None:
        """Start, restart or stop the second brain to match the settings."""
        self.brain.vault = self._vault()
        self.skills.vault = self._vault_folder()
        self.brain.exclude = brain.keywords(self.settings.get("second_brain_exclude", brain.DEFAULT_EXCLUDE))
        on = bool(self.settings.get("second_brain")) and sys.platform == "win32"
        videos = on and self.settings.get("second_brain_videos", True) and self.voice.whisper is not None
        if self.brain.running:
            self.brain.stop(summarize=not on)
        self.brain.listen_to_videos = (brain.make_video_ear(self.voice.whisper.transcribe,
                                                            busy=lambda: self.voice._nova_talking() or self.listening)
                                       if videos else None)
        if on:
            self.brain.start()
        self.agent.brain = self.brain if self.settings.get("second_brain") else None
        self._update(second_brain=self._brain_summary())

    def _act_second_brain(self, args: dict[str, Any]) -> dict[str, Any] | None:
        on = bool(args.get("on"))
        if on and not self.settings.get("second_brain_consented") and not args.get("consented"):
            return {"need_consent": "second_brain"}
        if on:
            self._save_setting("second_brain_consented", True)
            self._vault().ensure_layout()
        self._save_setting("second_brain", on)
        self._apply_second_brain()
        return None

    def _act_second_brain_settings(self, args: dict[str, Any]) -> dict[str, Any] | None:
        if "vault" in args:
            folder = str(args["vault"]).strip().strip('"')
            if not folder or not Path(folder).is_absolute():
                return {"ok": False, "error": "Give the whole folder path, e.g. C:\\Users\\you\\Documents\\Second Brain."}
            self._save_setting("second_brain_vault", folder)
            self._apply_pc_sync()  # the shared folder is the vault
        if "videos" in args:
            self._save_setting("second_brain_videos", bool(args["videos"]))
        if "exclude" in args:
            self._save_setting("second_brain_exclude", ", ".join(brain.keywords(str(args["exclude"])[:2000])))
        self._apply_second_brain()
        return None

    def _act_second_brain_now(self, _args: dict[str, Any]) -> None:
        threading.Thread(target=lambda: self.events.put(("toast", (f"Second brain: {self.brain.summarize_now()}", "ok"))),
                         name="NovaSecondBrainNow", daemon=True).start()

    def _act_open_vault(self, _args: dict[str, Any]) -> None:
        """Open the vault in Obsidian when it is installed; otherwise show the folder and where to get Obsidian."""
        from urllib.parse import quote
        folder = self._vault_folder()
        folder.mkdir(parents=True, exist_ok=True)
        if not app_window.obsidian_installed():
            app_window.open_path(folder)
            self._toast("Obsidian isn't installed yet: get it free from obsidian.md, then choose “Open folder as vault” "
                        f"and pick {folder}.", "info")
            return
        note = self.brain.vault.daily_path(datetime.now())
        app_window.open_path(f"obsidian://open?path={quote(str(note if note.exists() else folder))}")

    # ---------- the library: the owner's projects, repos and ideas by topic, in the second brain vault ----------

    def _library(self) -> library_store.Library:
        return library_store.Library(self._vault_folder())

    def _library_said(self, text: str) -> bool:
        """While the Library is on screen, short commands move it at once: "next", "open 3", "open robotics", "back"."""
        if not (self.library_open and self.ui.clients):
            return False
        command = library_store.parse_command(text)
        if command and command["command"] == "find":
            target = self._library().match(command["text"])
            command = {"command": "goto", **target} if target else None
        if not command:
            return False
        self.ui.emit({"type": "library_command", **command, "by": "voice"})
        self._set_voice_state(f"LIBRARY · {' '.join(text.split()).upper()[:48]}", "ok")
        return True

    def _open_library(self, text: str = "") -> str:
        """Nova opens the Library (at a topic or project when one was named)."""
        target = self._library().match(text) if text.strip() else None
        command = {"type": "library_command", "command": "show", **({"target": target} if target else {})}
        if self.ui.clients:
            self.ui.emit(command)
        else:
            self.events.put(("open_window", "open=library"))
        if text.strip() and target is None:
            return f"The library is open. Nothing in it is called {text}: tell the owner which topics there are if asked."
        return "The library is open on the screen" + (f" at {target['name']}." if target else ".")

    def _act_library(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, **self._library().snapshot()}

    def _act_library_topic(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, **self._library().topic(" ".join(str(args.get("name", "")).split())[:80])}

    def _act_library_save(self, args: dict[str, Any]) -> dict[str, Any]:
        text = lambda key: None if args.get(key) is None else str(args[key])  # noqa: E731
        try:
            project = self._library().save(str(args.get("title", "")), previous=str(args.get("previous") or ""),
                                           status=text("status"), topic=text("topic"), repo=text("repo"),
                                           next=text("next"), note=text("note"), new=bool(args.get("new")))
        except (ValueError, OSError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "saved": project.title, **self._library().snapshot()}

    def _act_library_delete(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self._library().delete(str(args.get("title", ""))):
            return {"ok": False, "error": "It isn't in the library any more."}
        return {"ok": True, **self._library().snapshot()}

    def _act_library_open(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """A project's repo (a web link or a folder on this PC), or its note in Obsidian."""
        project = self._library().find(str(args.get("title", "")))
        if project is None:
            return {"ok": False, "error": "It isn't in the library any more."}
        if args.get("obsidian"):
            return self._open_in_obsidian(self._library().folder / f"{project.title}.md")
        if not project.repo:
            return {"ok": False, "error": "No repo or folder saved for it yet: Edit to add one."}
        if urlsplit(project.repo).scheme in ("http", "https"):
            app_window.open_browser(project.repo)
            return None
        if not Path(project.repo).is_dir():
            return {"ok": False, "error": f"{project.repo} isn't a folder on this PC."}
        app_window.open_path(project.repo)
        return None

    def _act_library_view(self, args: dict[str, Any]) -> None:
        self.library_open = bool(args.get("open"))

    def _open_in_obsidian(self, path: Path) -> dict[str, Any] | None:
        from urllib.parse import quote
        if not app_window.obsidian_installed():
            return {"ok": False, "error": "Obsidian isn't installed yet: get it free from obsidian.md (SETTINGS → Downloads)."}
        app_window.open_path(f"obsidian://open?path={quote(str(path))}")
        return None

    # ---------- the news desk: a daily, searchable news database behind Nova's answers (news_intel) ----------

    def _news(self) -> NewsStore:
        if self.news_store is None:
            self.news_store = NewsStore(NewsConfig().db_path)
        return self.news_store

    def _news_config(self) -> NewsConfig:
        return NewsConfig(llm_model=self.agent.model, ollama_url=self.agent.base_url,
                          google_news_sites=tuple(self.state["settings"].get("news_outlets") or ()))

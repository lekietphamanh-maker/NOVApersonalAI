"""The owner's other PC: memory and the second brain through one synced folder. A mixin for AlfredApp."""
from __future__ import annotations

import threading
import time
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import app_window
import daily_brief
import fact_suggestions
import location as places
import pc_sync
from nova_log import LOG


class SyncActions:
    # ---------- the owner's other PC: memory and the second brain through one synced folder ----------

    def _apply_pc_sync(self) -> None:
        """Share remembered facts and tasks through the vault folder (which the owner syncs with Syncthing), or stop."""
        on = bool(self.settings.get("share_pcs"))
        self.memory.shared = pc_sync.SharedMemory(self._vault_folder(), self.pc) if on else None
        self.brain.vault = self._vault()  # only one of the PCs writes the wiki while shared
        self._update(pcs=self._pcs_state())

    def _sync_pcs(self) -> None:
        """Every minute while shared: take in what the other PC remembered or forgot, and say this PC is here."""
        if self.closing:
            return
        self.root.after(60_000, self._sync_pcs)
        self._sync_pcs_now()

    def _sync_pcs_now(self) -> None:
        shared = self.memory.shared
        if shared is None:
            return

        def work() -> None:
            try:
                changed = self.memory.merge_shared()
                shared.beat()
                self.events.put(("pcs", (changed, "")))
            except Exception as exc:  # the folder is on a drive that's gone, a file is locked by the sync tool...
                self.events.put(("pcs", (0, f"Couldn't use the shared folder: {exc}")))
        threading.Thread(target=work, name="NovaPcSync", daemon=True).start()

    def _pcs_state(self, error: str = "") -> dict[str, Any]:
        shared = self.memory.shared
        now = time.time()
        others = [{"pc": other["pc"], "seen": pc_sync.ago(now - other["seen"])} for other in (shared.others() if shared else [])[:4]]
        return {"on": shared is not None, "pc": self.pc, "folder": str(self._vault_folder()), "others": others,
                "wiki": self.brain.vault.wiki_writer() if shared else "", "error": error}

    def _act_pc_sync(self, args: dict[str, Any]) -> None:
        self._save_setting("share_pcs", bool(args.get("on")))
        self._apply_pc_sync()
        if self.memory.shared is not None:
            self._vault_folder().mkdir(parents=True, exist_ok=True)
            self._sync_pcs_now()

    def _act_wiki_here(self, _args: dict[str, Any]) -> None:
        self.brain.vault.claim_wiki()
        self._update(pcs=self._pcs_state())
        self._toast("This PC writes the second brain's wiki now; the other PC leaves it to this one.", "ok")

    def _act_open_photos(self, _args: dict[str, Any]) -> None:
        folder = self.creative.photo_folder
        folder.mkdir(parents=True, exist_ok=True)
        app_window.open_path(folder)

    def _act_location_forget(self, _args: dict[str, Any]) -> None:
        self.location.forget()
        self._update(weather_now=None, local_news=[])

    def _find_place_in_background(self, find) -> None:
        self._set_voice_state("FINDING YOUR LOCATION…", "info")

        def run() -> None:
            try:
                place = find()
                how = f" (from {place['how']})" if place.get("how") else ""
                self.events.put(("toast", (f"Location: {places.label(place)}{how}. Ask “Hey Nova, what's the weather?”", "ok")))
            except Exception as exc:
                self.events.put(("toast", (f"Couldn't set the location: {exc}", "warn")))
            self.events.put(("voice_state", ("MIC ON · SAY “HEY NOVA”" if self.state["switches"]["mic"] else "READY", "idle")))
        threading.Thread(target=run, name="AlfredLocation", daemon=True).start()

    def _refresh_weather(self, repeat: bool = True, news: bool = False) -> None:
        """The WEATHER readout every 30 minutes, and local news with the brief (only once a location is set)."""
        if self.closing:
            return
        if self.location.place is not None:
            with_news = news or self.state["switches"].get("brief", False)

            def fetch() -> None:
                try:
                    self.events.put(("weather_now", self.location.weather_summary()))
                    if with_news:
                        self.events.put(("local_news", self.location.local_news()))
                except Exception:
                    LOG.info("weather refresh failed", exc_info=True)
                    pass  # offline: the readout keeps its last value
            threading.Thread(target=fetch, name="AlfredWeather", daemon=True).start()
        if repeat:
            self.root.after(30 * 60 * 1000, self._refresh_weather)

    def _load_brief(self, force: bool) -> bool:
        """Shows today's saved brief, or fetches a new one (True when a fetch started)."""
        interests, region = self.state["settings"]["interests"], self.state["settings"]["brief_region"]
        outlets = self.state["settings"]["news_outlets"]
        self.agent.brief = lambda: daily_brief.as_text(self.state["brief"])
        cached = None if force else daily_brief.load_today(interests, region, outlets)
        if cached is not None:
            self._update(brief=cached)
            return False
        if self.state["brief_loading"]:
            return True
        self._update(brief_loading=True)

        def fetch() -> None:
            try:
                brief = daily_brief.refresh(interests, region, outlets)
            except Exception as exc:  # always answered, so the brief never stays "loading" (nor its scheduled run)
                LOG.warning("brief failed", exc_info=True)
                brief = daily_brief.empty(date.today(), region, interests, outlets, [f"the brief: {exc}"])
            self.events.put(("brief", brief))
        threading.Thread(target=fetch, name="AlfredBrief", daemon=True).start()
        return True

    def _act_open_url(self, args: dict[str, Any]) -> dict[str, Any] | None:
        url = str(args.get("url", ""))
        if urlsplit(url).scheme not in ("http", "https"):
            return {"ok": False, "error": "Only web links can be opened."}
        app_window.open_browser(url)  # the user's own browser, not the HUD window
        return None

    def _act_heart(self, args: dict[str, Any]) -> None:
        """Heart rate from a Bluetooth band; remembered like the other switches."""
        on = bool(args.get("on"))
        self._save_setting("heart_on", on)
        if on:
            self.heart.start()
            self.agent.fitness = self.heart
        else:
            self.heart.stop()
            self.agent.fitness = None
        self._update(heart={"on": on, "status": "Starting…" if on else "", "bpm": None})

    def _act_walkthrough_next(self, _args: dict[str, Any]) -> None:
        if self.walkthrough is not None:
            self.walkthrough.next()

    def _act_walkthrough_stop(self, _args: dict[str, Any]) -> None:
        self._stop_walkthrough()
        threading.Thread(target=self._clear_overlays, daemon=True).start()

    def _act_cancel_timer(self, args: dict[str, Any]) -> None:
        self.timers.cancel_id(int(args.get("id") or 0))

    def _suggest_facts(self, said: str) -> None:
        """Off the answer's path: what the owner just said, read by the local model for facts worth keeping."""
        memory = self.memory
        known = [item["fact"] for item in memory.list_facts(limit=1000)]
        added = [memory.suggest_fact(fact) for fact in fact_suggestions.suggest(said, self.agent.ask_local, known)]
        if any(added):
            self.events.put(("fact_suggestions", None))

    def _act_fact_suggestion(self, args: dict[str, Any]) -> dict[str, Any]:
        """The owner's answer to one suggestion: keep saves it as a fact, anything else dismisses it for good."""
        try:
            suggestion_id = int(args.get("id"))
        except (TypeError, ValueError):
            return {"ok": False, "error": "Which suggestion?"}
        memory = self.memory
        if args.get("keep") is True:
            if memory.approve_suggestion(suggestion_id) is None:
                return {"ok": False, "error": "That suggestion is gone."}
            self._refresh_tasks()
        else:
            memory.dismiss_suggestion(suggestion_id)
        self._update(fact_suggestions=memory.suggested_facts())
        return {"ok": True}

    def _act_forget_fact(self, args: dict[str, Any]) -> None:
        self.memory.delete_fact(int(args.get("id") or 0))
        self._refresh_tasks()

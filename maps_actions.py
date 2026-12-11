"""The World view, offline knowledge (Wikipedia, notes by meaning, kept city roads) and fastest routes. A mixin for
AlfredApp."""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Any

import notes_search
import offline_wikipedia
from hardware_advisor import pull_model
from news_intel import assistant as news_assistant, pipeline as news_pipeline
from news_intel.config import data_dir as news_data_dir
from nova_log import LOG


class MapsActions:
    # ---------- the World view: public feeds and the news desk on a globe (world_monitor) ----------

    def _world_news(self, days: int) -> list[dict[str, Any]] | None:
        return self._news().search(days=days, limit=400) if self.settings.get("news_on") else None

    def _act_world(self, args: dict[str, Any]) -> dict[str, Any]:
        """The globe's events: at once when the feeds are fresh, otherwise fetched on a thread and sent when ready."""
        days, force = int(args.get("days") or 1), bool(args.get("force"))
        if self.world_monitor.cached() and not force:
            return {"ok": True, **self.world_monitor.events(days)}

        def fetch() -> None:
            self.ui.emit({"type": "world_data", **self.world_monitor.events(days, force)})
        threading.Thread(target=fetch, name="NovaWorld", daemon=True).start()
        return {"ok": True, "loading": True}

    def _world_tool(self, action: str, place: str, days: int) -> str:
        """Nova's "world" tool: the answer for Claude or the local model, and the HUD's globe flies to the place."""
        days = max(1, min(int(days or 1), 7))
        if action == "show":
            found, text = (self.world_monitor.places.find(place) if place else None), ""
        else:
            text, found = self.world_monitor.brief(place, days)
        focus: dict[str, Any] = {"type": "world_focus", "days": days, "name": found["name"] if found else "the world"}
        if found:
            west, south, east, north = found["bbox"]
            span = max((east - west) % 360 or 360, (north - south) * 1.4)
            focus.update(lon=found["lon"], lat=found["lat"], zoom=max(1.0, min(5.0, 150 / max(span, 1))))
        else:
            focus.update(lon=20, lat=20, zoom=1)
        self.ui.emit(focus)
        if action == "show":
            return f"The World view is open on {focus['name']}. Say so in a few words."
        return text

    # ---------- offline knowledge: Wikipedia on this PC, searching the notes by meaning, kept city roads ----------

    def _embedding_model_ready(self) -> bool:
        return any(name.split(":")[0] == notes_search.MODEL for name in self.state.get("model", {}).get("installed") or [])

    def _knowledge_state(self) -> dict[str, Any]:
        installed = {path.name: path.stat().st_size for path in self.wikipedia.installed()}
        packs = []
        for pack in offline_wikipedia.PACKS:
            files = [name for name in installed if name.startswith(f"{pack.name}_{pack.flavour}_")]
            found = self.knowledge["packs"].get(pack.key) or {}
            packs.append({"key": pack.key, "title": pack.title, "bytes": found.get("bytes", 0),
                          "file": files[0] if files else "", "size": installed.get(files[0], 0) if files else 0})
        return {"packs": packs, "downloading": self.knowledge["downloading"],
                "notes": {**self.knowledge["notes"], "count": self.notes_index.count(), "model": self._embedding_model_ready(),
                          "vault": str(self._vault_folder())},
                "cities": self.router.kept_cities(), "city": self._route_city()}

    def _apply_knowledge(self) -> None:
        self.agent.wikipedia = self.wikipedia.search if self.wikipedia.installed() else None
        self.agent.notes_search = self.notes_index.search if self.notes_index.count() and self._embedding_model_ready() else None
        self._update(knowledge=self._knowledge_state())

    def _act_knowledge_catalog(self, _args: dict[str, Any]) -> dict[str, Any]:
        """The sizes of the Wikipedia files Kiwix has now (fetched on a thread)."""
        def fetch() -> None:
            for pack in offline_wikipedia.PACKS:
                try:
                    found = self.wikipedia.find(pack)
                except (OSError, ValueError):
                    found = None
                if found:
                    self.knowledge["packs"][pack.key] = found
            self.events.put(("knowledge", None))
        threading.Thread(target=fetch, name="NovaKnowledgeCatalog", daemon=True).start()
        return {"ok": True}

    def _act_knowledge_download(self, args: dict[str, Any]) -> dict[str, Any] | None:
        key = str(args.get("key") or "")
        if key not in {pack.key for pack in offline_wikipedia.PACKS} or self.knowledge["downloading"]:
            return {"ok": False, "error": "Nothing to download right now."}
        pack = offline_wikipedia.pack(key)
        size = int((self.knowledge["packs"].get(key) or {}).get("bytes") or 0)
        if not args.get("consented"):
            return {"need_consent": "knowledge", "detail": {"title": pack.title, "gb": round(size / 1e9, 1) if size else None}}
        if size and not self.wikipedia.free_space_ok(size):
            return {"ok": False, "error": f"Not enough free disk space for {pack.title} ({size / 1e9:.1f} GB plus room to spare)."}
        self.knowledge["downloading"] = {"key": key, "done": 0, "total": size}
        self._update(knowledge=self._knowledge_state())

        def download() -> None:
            last = [0.0]

            def progress(done: int, total: int) -> None:
                if time.monotonic() - last[0] > 1:
                    last[0] = time.monotonic()
                    self.knowledge["downloading"] = {"key": key, "done": done, "total": total}
                    self.events.put(("knowledge", None))
            try:
                self.wikipedia.download(pack, progress)
                self.events.put(("toast", (f"{pack.title} is on this PC: Nova can look things up offline now.", "ok")))
            except Exception as exc:
                self.events.put(("warning", f"{pack.title} didn't finish downloading: {exc}"))
            finally:
                self.knowledge["downloading"] = None
                self.events.put(("knowledge", None))
        threading.Thread(target=download, name="NovaWikipedia", daemon=True).start()
        return None

    def _act_knowledge_remove(self, args: dict[str, Any]) -> None:
        name = Path(str(args.get("file") or "")).name
        if name.endswith(".zim"):
            self.wikipedia.remove(self.wikipedia.folder / name)
        self._apply_knowledge()

    def _act_notes_index(self, _args: dict[str, Any]) -> dict[str, Any] | None:
        """Reads the notes again by meaning (downloading the small embedding model first if it isn't here)."""
        if self.knowledge["notes"].get("busy"):
            return {"ok": False, "error": "Already reading your notes."}
        self.knowledge["notes"] = {"busy": True, "status": "Starting…"}
        self._update(knowledge=self._knowledge_state())

        def index() -> None:
            try:
                if not self._embedding_model_ready():
                    pull_model(self.agent.base_url, notes_search.MODEL,
                               lambda text: self._knowledge_status(f"Getting the meaning model: {text}"))
                    self._status_worker()  # the model list now has the meaning model
                done = self.notes_index.refresh(self._vault_folder(),
                                                lambda count, total: self._knowledge_status(f"Reading notes {count}/{total}…"))
                self.knowledge["notes"] = {"busy": False, "status": f"Up to date: {done['notes']} notes ({done['read']} read again)."}
            except Exception as exc:
                self.knowledge["notes"] = {"busy": False, "status": f"Couldn't read the notes: {exc}"}
            self.events.put(("knowledge", None))
        threading.Thread(target=index, name="NovaNotesIndex", daemon=True).start()
        return None

    def _knowledge_status(self, text: str) -> None:
        self.knowledge["notes"] = {"busy": True, "status": text}
        self.events.put(("knowledge", None))

    def _act_obs_password(self, args: dict[str, Any]) -> None:
        self._save_setting("obs_password", str(args.get("password") or "")[:120])
        self.agent.obs_password = str(self.settings.get("obs_password") or "")

    def _act_keep_city(self, args: dict[str, Any]) -> dict[str, Any]:
        city = " ".join(str(args.get("city") or self._route_city()).split())
        if not city:
            return {"ok": False, "error": "Save your city in Settings first (Location), or type one."}

        def keep() -> None:
            try:
                name = self.router.keep_city(city)
                self.events.put(("toast", (f"{name}'s roads are kept on this PC: routes there work offline.", "ok")))
            except (ValueError, OSError) as exc:
                self.events.put(("warning", f"Couldn't keep {city}'s roads: {exc}"))
            self.events.put(("knowledge", None))
        threading.Thread(target=keep, name="NovaKeepCity", daemon=True).start()
        return {"ok": True}

    # ---------- fastest routes on OpenStreetMap roads (routes.py), shown on the Route screen ----------

    def _route_city(self) -> str:
        place = getattr(self.agent.location, "place", None) if self.agent.location is not None else None
        if not place:
            return ""
        from location import label
        return label(place)

    def _route_tool(self, start: str, end: str, stops: list[str], mode: str, best_order: bool) -> str:
        try:
            first = self.router.geocode(start)  # kept, so route() below doesn't ask again
            # The globe flies to the city at once, while the roads are worked out.
            self.ui.emit({"type": "route_focus", "name": first["name"], "lat": first["lat"], "lon": first["lon"]})
        except (ValueError, OSError):
            pass  # route() below says what went wrong
        try:
            found = self.router.route(start, end, stops, mode, best_order)
        except ValueError as exc:
            self.ui.emit({"type": "route_error", "text": f"No route: {exc}."})
            return f"Not done: {exc}."
        except OSError as exc:  # the map servers are out of reach: Claude can still give directions from the web
            self.ui.emit({"type": "route_error", "text": f"The map servers didn't answer ({exc})."})
            from tool_registry import NotHere
            raise NotHere(f"the map servers (OpenStreetMap) didn't answer: {exc}") from exc
        data = {key: getattr(found, key) for key in ("places", "mode", "seconds", "metres", "legs", "line", "searched",
                                                      "roads", "reordered")}
        self.ui.emit({"type": "route_view", "route": {**data, "google_maps": found.google_maps()}})
        return found.summary()

    def _act_route(self, args: dict[str, Any]) -> dict[str, Any]:
        """The Route screen's form: worked out on a thread (the map data can take a while), then drawn."""
        start, end = " ".join(str(args.get("start") or "").split()), " ".join(str(args.get("end") or "").split())
        if not start or not end:
            return {"ok": False, "error": "Say where from and where to."}
        stops = [stop.strip() for stop in str(args.get("stops") or "").split(",") if stop.strip()][:4]
        mode = str(args.get("mode") or "motorbike")
        def work() -> None:
            try:
                self._route_tool(start, end, stops, mode, True)
            except Exception:
                LOG.info("route failed", exc_info=True)
                pass  # already shown on the Route screen
        threading.Thread(target=work, name="NovaRoute", daemon=True).start()
        return {"ok": True}

    def _news_lookup(self, query: str, category: str, days: int, offset_days: int) -> str:
        return news_assistant.lookup(self._news(), query, category, days, offset_days)

    def _news_state(self, status: str = "") -> dict[str, Any]:
        from news_intel.config import gnews_key
        on = bool(self.settings.get("news_on"))
        state: dict[str, Any] = {"on": on, "running": self.news_running, "status": status, "key": bool(gnews_key()),
                                 "last": None, "total": 0, "at": str(self.settings.get("news_run_at") or "06:00")}
        if on or self.news_store is not None:
            try:
                runs = self._news().runs(1)
                state["total"] = self._news().counts().get("total", 0)
                if runs:
                    last = runs[0]
                    state["last"] = {key: last[key] for key in ("started_at", "finished_at", "collected", "added",
                                                                "duplicates", "processed", "failed", "providers")}
                    state["last"]["errors"] = last["errors"][:6]
            except Exception as exc:  # a locked or damaged database shows as a problem, it doesn't stop Nova
                state["status"] = f"The news database couldn't be read: {exc}"
        return state

    def _act_news(self, args: dict[str, Any]) -> dict[str, Any] | None:
        on = bool(args.get("on"))
        if on and not self.settings.get("news_consented") and not args.get("consented"):
            return {"need_consent": "news"}
        if on:
            self._save_setting("news_consented", True)
        self._save_setting("news_on", on)
        self.agent.news = self._news_lookup if on else None
        self._update(news=self._news_state())  # when on, the scheduler runs it within a minute if today's run is due
        return None

    def _act_news_run(self, _args: dict[str, Any]) -> dict[str, Any] | None:
        if self.news_running:
            return {"ok": False, "error": "The news desk is already collecting."}
        self._start_news_run()
        return None

    def _start_news_run(self) -> None:
        self.news_running = True
        self._update(news={"running": True, "status": "Starting…"})
        config = self._news_config()

        def work() -> None:
            try:
                report = news_pipeline.run(config, self._news(), progress=lambda text: self.events.put(("news_progress", text)))
                self.events.put(("news_done", f"Done: {report.line()}."))
            except Exception as exc:  # reported, never crashes Nova
                self.events.put(("news_done", f"The run stopped: {exc}"))
        threading.Thread(target=work, name="NovaNewsDesk", daemon=True).start()

    def _act_news_key(self, args: dict[str, Any]) -> dict[str, Any] | None:
        key = str(args.get("key", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9]{20,64}", key):
            return {"ok": False, "error": "That doesn't look like a GNews API key (gnews.io → Dashboard → API key)."}
        path = news_data_dir() / "gnews_api_key"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key, encoding="utf-8")
        self._update(news=self._news_state())
        self._toast("GNews key saved on this PC. The next run uses it.", "ok")
        return None

    def _act_news_key_forget(self, _args: dict[str, Any]) -> None:
        (news_data_dir() / "gnews_api_key").unlink(missing_ok=True)
        self._update(news=self._news_state())

    def _act_news_search(self, args: dict[str, Any]) -> dict[str, Any]:
        days = max(1, min(int(args.get("days") or 1), 365))
        category = str(args.get("category") or "")
        rows = self._news().search(" ".join(str(args.get("query") or "").split())[:200], category, days, 0, "", 25)
        items = [{"title": row["title"], "publisher": row["publisher"], "published_at": row["published_at"],
                  "url": row["original_url"], "summary": row["summary"] or row["description"], "category": row["category"],
                  "importance": row["importance"], "facts": row["key_facts"][:3]} for row in rows]
        runs = self._news().runs(1)
        return {"ok": True, "items": items, "briefing": runs[0]["briefing"] if runs else ""}

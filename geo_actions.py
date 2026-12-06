"""Geo's photo locator, wired into Nova: the Locate panel's actions, "Geo, where was this taken?", and photos sent on
Telegram. A mixin for AlfredApp; the locating itself is geolocate.py.

The photo is held in memory only (never written to disk) and let go after HOLD_SECONDS or when the next one comes.
"""
from __future__ import annotations

import threading
import time
from dataclasses import replace
from typing import Any, Callable

import api_brains
import geolocate
import roommasters

HOLD_SECONDS = 30 * 60
TIER_RANK = {"unknown": 0, "area": 1, "nearby": 2, "exact": 3}
NO_PHOTO = ("Show Geo the photo first: drop it, paste it or pick it in Geo's Locate panel, or send it to me on Telegram. "
            "Then ask again.")


class GeoActions:
    _held_photo: geolocate.Photo | None = None
    _held_at = 0.0
    _locating = threading.Lock()

    def _hold_photo(self, data: bytes, source: str) -> geolocate.Photo:
        photo = geolocate.prepare(data)  # raises ValueError for anything that isn't a usable photo
        self._held_photo, self._held_at = photo, time.monotonic()
        self.ui.emit({"type": "locate", "stage": "held", "source": source, "gps": photo.had_gps,
                      "warning": geolocate.GPS_WARNING if photo.had_gps else ""})
        return photo

    def _photo_in_hand(self) -> geolocate.Photo | None:
        if self._held_photo is not None and time.monotonic() - self._held_at > HOLD_SECONDS:
            self._held_photo = None
        return self._held_photo

    def _act_locate_photo(self, args: dict[str, Any]) -> dict[str, Any]:
        """The Locate panel: a dropped, pasted or picked photo. Geo looks at once; the answer comes as a locate event."""
        try:
            photo = self._hold_photo(geolocate.from_data_url(str(args.get("image") or "")), "panel")
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        threading.Thread(target=self._locate_and_say, args=(photo,), name="NovaGeoLocate", daemon=True).start()
        return {"ok": True, "gps": photo.had_gps}

    def _locate_and_say(self, photo: geolocate.Photo) -> None:
        said = self.locate_photo(lambda name, arguments: self._ask_and_wait(name, arguments), photo)
        self.voice.say(said)

    def _telegram_photo(self, data: bytes) -> str:
        """A photo sent on Telegram: held for "where was this taken?"."""
        try:
            photo = self._hold_photo(data, "telegram")
        except ValueError as exc:
            return f"I can't use that one: {exc}."
        return ("Got the photo. " + (geolocate.GPS_WARNING + " " if photo.had_gps else "")
                + "Ask me \"where was this taken?\" and Geo will look.")

    def _claude_looker(self) -> Callable[[bytes, str], str] | None:
        """Claude, when the owner has a Claude API brain and the privacy setting lets their things go online."""
        if self._private_topics() == "personal":
            return None
        entry = next((item for item in [self._api_entry(), *self._api_entries()]
                      if item is not None and item.provider == "anthropic" and self._api_key(item)), None)
        if entry is None:
            return None
        key = self._api_key(entry)
        return lambda image, question: api_brains.look_at_picture(entry, key, image, question)

    def locate_photo(self, approve: Callable[[str, dict[str, Any]], bool], photo: geolocate.Photo | None = None) -> str:
        """Where the held photo was taken, said in Geo's words. The vision model on this PC looks first; Claude only
        after the owner says yes to sending the photo online."""
        photo = photo or self._photo_in_hand()
        if photo is None:
            self.ui.emit({"type": "room_open", "id": "world", "satellite": "locate"})
            return NO_PHOTO
        if not self._locating.acquire(blocking=False):
            return "Geo is still looking at the last photo."
        try:
            located = self._look(photo, approve)
        finally:
            self._locating.release()
        if located is None:
            self.ui.emit({"type": "locate", "stage": "failed"})
            return ("Geo needs eyes for this: get the vision model in SETTINGS → Downloads (it runs on this PC), or add a "
                    "Claude API brain.")
        located = replace(located, place=geolocate.name_place(located))
        said = geolocate.spoken(located)
        self.ui.emit({"type": "locate", "stage": "done", "result": located.as_dict(), "say": said,
                      "gps": photo.had_gps, "warning": geolocate.GPS_WARNING if photo.had_gps else ""})
        self._geo_note(geolocate.history_line(located))
        return said + (" " + geolocate.GPS_WARNING if photo.had_gps else "")

    def _look(self, photo: geolocate.Photo, approve: Callable[[str, dict[str, Any]], bool]) -> geolocate.Located | None:
        local_model = self.state["model"].get("vision")
        claude = self._claude_looker()
        located = None
        if local_model:
            self.ui.emit({"type": "locate", "stage": "looking", "by": "the vision model on this PC"})
            try:
                located = geolocate.judge(geolocate.ask_local(self.agent.base_url, local_model, photo.jpeg),
                                          brain="the vision model on this PC")
            except Exception as exc:  # Ollama stopped or the model failed: Claude may still look, if allowed
                self.ui.emit({"type": "locate", "stage": "note", "text": f"The vision model failed: {type(exc).__name__}."})
        if claude is None or (located is not None and located.tier in ("exact", "nearby")):
            return located
        so_far = f"I can only narrow it to {located.guess or 'a rough area'}." if located and located.guess else \
            "The vision model on this PC can't place it." if local_model else "Nova has no vision model on this PC."
        if not approve("send_online", {
                "summary": f"{so_far} Send the photo to Claude for a closer look? It leaves this PC (no GPS or camera "
                           "details: those were removed).\n\nNo keeps it on this PC.",
                "speak": f"{so_far} Should I send the photo to Claude for a closer look? Say yes, or no to keep it on this PC."}):
            return located
        self.ui.emit({"type": "locate", "stage": "looking", "by": "Claude (online)"})
        try:
            online = geolocate.judge(geolocate.parse_answer(claude(photo.jpeg, geolocate.PROMPT)), brain="Claude (online)")
        except api_brains.Unavailable as exc:
            self.ui.emit({"type": "locate", "stage": "note", "text": f"Claude couldn't look: {exc}."})
            return located
        if located is None or TIER_RANK[online.tier] >= TIER_RANK[located.tier]:
            return online
        return located

    def _geo_note(self, line: str) -> None:
        """Geo's history: one line in his notebook (the result, never the photo)."""
        vault = getattr(self.agent.priming, "vault", None)
        if vault is None:
            return
        try:
            roommasters.Notebook(vault, "world").add(line)
        except (OSError, ValueError):
            pass  # the notebook is a nicety: the answer was already given

"""Roommasters in the HUD: each one's own brain and voice, Nova's delegation, links (roommasters.py). A mixin for
AlfredApp."""
from __future__ import annotations

import threading
from typing import Any

import api_brains
import cloud_agents
import cloud_brain
import piper_voice
import roommasters
import rooms


class RoommasterActions:
    # ---------- Roommasters: each one's own brain and voice, Nova's delegation, links (roommasters.py) ----------

    def _roommaster_settings(self) -> dict[str, dict[str, Any]]:
        raw = self.settings.get("roommasters")
        return {room_id: dict(raw[room_id]) for room_id in rooms.ROOMS
                if isinstance(raw, dict) and isinstance(raw.get(room_id), dict)}

    def _online_brain(self, key: str) -> Any:
        """An online brain a Roommaster uses on its own: "api:<entry id>" (an API key) or "cloud:<agent>" (a signed-in
        agent). None when it isn't set up; that Roommaster then uses Nova's online brain."""
        kind, _, name = key.partition(":")
        if kind == "api":
            entry = next((item for item in self._api_entries() if item.id == name), None)
            if entry is None or (self._api_key(entry) is None and not api_brains.provider(entry.provider).key_optional):
                return None
            if entry.provider == "anthropic":
                model = entry.model if entry.model in cloud_brain.MODELS else self.settings.get("claude_model", cloud_brain.DEFAULT_MODEL)
                return cloud_brain.CloudBrain(self._api_key(entry), model,
                                              self.settings.get("claude_effort", cloud_brain.DEFAULT_EFFORT))
            return api_brains.OpenAIBrain(entry.base_url, self._api_key(entry) or "", entry.model, entry.label)
        if kind == "cloud":
            agent = next((item for item in cloud_agents.AGENTS if item.key == name), None)
            if agent is None or cloud_agents.find(agent) is None:
                return None
            return cloud_agents.CliBrain(agent)
        return None

    def _apply_roommasters(self) -> None:
        saved = self._roommaster_settings()
        brains = {room_id: roommasters.RoomBrain.from_settings(raw) for room_id, raw in saved.items()}
        wanted = {brain.online for brain in brains.values() if brain.online and brain.mode in ("auto", "online")}
        old = self.agent.online_brains
        built = {key: old.get(key) or self._online_brain(key) for key in wanted}
        for key, brain in old.items():
            if built.get(key) is not brain and hasattr(brain, "close"):
                brain.close()
        self.agent.online_brains = {key: brain for key, brain in built.items() if brain is not None}
        self.agent.room_brains = brains
        self.agent.delegate_rooms = self.settings.get("roommasters_delegate", True) is not False
        self._room_voice(self.agent.active_room)
        online = [{"id": f"api:{entry.id}", "label": entry.label} for entry in self._api_entries()]
        online += [{"id": f"cloud:{item.key}", "label": item.label} for item in cloud_agents.AGENTS
                   if cloud_agents.find(item) is not None]
        self._update(roommasters={
            "delegate": self.agent.delegate_rooms,
            "rooms": {room_id: {**brains.get(room_id, roommasters.RoomBrain()).as_dict(),
                                "voice": self._natural_voice_of(room_id) or "",
                                "online_ready": not brains.get(room_id) or not brains[room_id].online
                                                or brains[room_id].online in self.agent.online_brains}
                      for room_id in rooms.ROOMS},
            "voices": [name for name, (path, _mb) in piper_voice.VOICES.items() if path.startswith("kokoro:")],
            "online": online})

    def _act_roommaster(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """Settings → Roommasters: one Roommaster's brain (Nova's, this PC, Auto or online), local model and voice."""
        room_id = args.get("id")
        if room_id not in rooms.ROOMS:
            return {"ok": False, "error": "Unknown Roommaster."}
        current = self._roommaster_settings()
        brain = roommasters.RoomBrain.from_settings({**current.get(room_id, {}), **args})
        voice = str(args.get("voice", current.get(room_id, {}).get("voice")) or "")
        current[room_id] = {**brain.as_dict(), "voice": voice if voice in piper_voice.VOICES else ""}
        self._save_setting("roommasters", current)
        self._apply_roommasters()
        return {"ok": True}

    def _act_roommasters_delegate(self, args: dict[str, Any]) -> None:
        self._save_setting("roommasters_delegate", bool(args.get("on")))
        self._apply_roommasters()

    def _act_link_end(self, _args: dict[str, Any]) -> None:
        self.agent.end_link()  # no lock: it only drops the link, even mid-turn

    def _on_room(self, event: dict[str, Any]) -> None:
        """From the agent's turn (its thread): who answers now, what each Roommaster does, and the link on screen. The
        voice switches right here, before the first sentence of that Roommaster's answer is queued."""
        kind = event.get("type")
        if kind == "room_turn":
            self._room_voice(event.get("id"))
        elif kind == "link_post" and event.get("say") and self.state["switches"]["speak"]:
            helper = event.get("id")
            self.voice.say(str(event["say"]), natural=self._natural_voice_of(helper) or "",
                           neural=self._neural_voice_of(helper), delivery=roommasters.DELIVERY.get(helper, (1.0, 1.0)))
        if kind in ("link_start", "link_end"):
            link = self.agent.active_link if kind == "link_start" else None
            self._update(link={"lead": link.lead, "helpers": list(link.helpers)} if link else None)
        self.ui.emit(event)

    def _act_room(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """The HUD reports which orbit room is open; its manager (rooms.py) focuses the next local turn. None = home."""
        room = args.get("id")
        self.agent.active_room = room if room in rooms.ROOMS else None
        self._room_voice(self.agent.active_room)  # the open agent speaks in its own voice
        return None

    def _open_room(self, room_id: str, satellite: str = "") -> str:
        """Summon a room's agent by voice ("Hey Nova, Memo"; "Geo, globe" opens that satellite too): open its room in
        the HUD and focus the local turn on it."""
        if room_id not in rooms.ROOMS and room_id != "max":
            return ""
        self.agent.active_room = room_id if room_id in rooms.ROOMS else None
        self._room_voice(self.agent.active_room)
        self.ui.emit({"type": "room_open", "id": room_id, "satellite": satellite})
        return ""

    def _act_send(self, args: dict[str, Any]) -> dict[str, Any] | None:
        text = str(args.get("text", "")).strip()[:4000]
        if not text:
            return {"ok": False}
        if self._library_said(text):
            return None
        skill = self.skills.match(text)
        if skill is not None:
            return self._start_skill(skill, said=text)
        if self.state["busy"]:
            return {"ok": False, "error": "Nova is still working on the last request. Esc stops it."}
        self.voice.stop_speaking()
        self._stop_walkthrough()  # a new question replaces the walkthrough
        self._append_chat("YOU", text, "user")
        self._set_busy(True)
        threading.Thread(target=self._chat_worker, args=(text,), daemon=True).start()
        return None

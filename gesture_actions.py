"""The owner's own gestures: a recorded hand pose, or ☝ / 🤟, doing an action they chose. A mixin for AlfredApp."""
from __future__ import annotations

import uuid
from typing import Any

import media_keys
from gesture_control import BUILT_IN_POSES

GESTURE_ACTIONS = {"volume_up": "Volume up", "volume_down": "Volume down", "mute": "Mute", "play_pause": "Play / pause",
                   "next": "Next song or video", "previous": "Previous song or video", "creative": "Open creative mode",
                   "library": "Open or close the Library", "stop": "Stop Nova (like Esc)", "ask": "Ask Nova something"}
POSE_NAMES = {"Pointing_Up": "☝ pointing up", "ILoveYou": "🤟 love-you sign", "record": "your own pose"}


class GestureActions:
    # ---------- the owner's own gestures: a recorded hand pose, or ☝ / 🤟, doing an action they chose ----------

    def _custom_gestures(self) -> list[dict[str, Any]]:
        return [item for item in self.settings.get("custom_gestures", []) if isinstance(item, dict) and item.get("id")]

    def _gestures_state(self) -> dict[str, Any]:
        return {"custom": [{"id": item["id"], "name": item["name"], "action": item["action"], "phrase": item.get("phrase", ""),
                            "pose": item.get("pose", ""), "samples": len(item.get("samples") or [])}
                           for item in self._custom_gestures()],
                "actions": GESTURE_ACTIONS, "recording": bool(getattr(self, "gesture_recording", False))}

    def _save_custom_gestures(self, items: list[dict[str, Any]]) -> None:
        self._save_setting("custom_gestures", items)
        self.gestures.custom = items
        self._update(gestures=self._gestures_state())

    def _act_gesture_add(self, args: dict[str, Any]) -> dict[str, Any] | None:
        name = " ".join(str(args.get("name", "")).split())[:30]
        action, pose = str(args.get("action", "")), str(args.get("pose", "record"))
        phrase = " ".join(str(args.get("phrase", "")).split())[:200]
        items = self._custom_gestures()
        if not name:
            return {"ok": False, "error": "Give the gesture a name."}
        if action not in GESTURE_ACTIONS or pose not in ("record", *BUILT_IN_POSES):
            return {"ok": False, "error": "Choose what the gesture does."}
        if action == "ask" and not phrase:
            return {"ok": False, "error": "Write what Nova should be asked, e.g. what's the weather today?"}
        if any(item["name"].casefold() == name.casefold() for item in items):
            return {"ok": False, "error": f"You already have a gesture called {name}."}
        taken = next((item["name"] for item in items if pose != "record" and item.get("pose") == pose), "")
        if taken:
            return {"ok": False, "error": f"{POSE_NAMES[pose]} already does “{taken}”: delete that one first."}
        if self.gesture_recording:
            return {"ok": False, "error": "Nova is already recording a gesture."}
        just_started = not self.gestures.running
        if just_started:
            needed = self._act_gestures({"on": True, "consented": args.get("consented")})
            if needed:
                return needed  # the page asks for the webcam first, then sends this again
        spec = {"id": uuid.uuid4().hex[:8], "name": name, "action": action, "phrase": phrase if action == "ask" else ""}
        if pose != "record":
            self._save_custom_gestures(items + [{**spec, "pose": pose}])
            self._toast(f"Saved: {POSE_NAMES[pose]} → {GESTURE_ACTIONS[action]}.", "ok")
            return None
        seconds = 4.5 if just_started else 3.2  # a webcam that is just starting needs a moment
        self.gesture_recording = True
        self._update(gestures={"recording": True})
        self.gestures.record(seconds, lambda samples: self.events.put(("gesture_recorded", (spec, samples))))
        self.root.after(int((seconds + 4) * 1000), lambda: self._gesture_recorded(spec, None))  # the webcam never answered
        return None

    def _gesture_recorded(self, spec: dict[str, Any], samples: list[list[float]] | None) -> None:
        if not self.gesture_recording:
            return  # already done (the time-out after a finished recording)
        self.gesture_recording = False
        if samples is None:
            self.gestures._recording = None
            self._toast("The webcam didn't send pictures in time. Check that Gestures is on and the webcam works, then try again.", "warn")
        elif len(samples) < 6:
            self._toast("Nova couldn't see your hand clearly. Hold the pose inside the webcam's view, in good light, and try again.", "warn")
        else:
            self._save_custom_gestures(self._custom_gestures() + [{**spec, "samples": samples}])
            self._toast(f"Saved “{spec['name']}” → {GESTURE_ACTIONS[spec['action']]}. Hold the pose half a second to use it.", "ok")
            return
        self._update(gestures=self._gestures_state())

    def _act_gesture_delete(self, args: dict[str, Any]) -> None:
        self._save_custom_gestures([item for item in self._custom_gestures() if item["id"] != str(args.get("id", ""))])

    def _run_own_gesture(self, gesture_id: str) -> None:
        spec = next((item for item in self._custom_gestures() if item["id"] == gesture_id), None)
        if spec is None:
            return
        action = spec["action"]
        if action in media_keys.ACTIONS:
            media_keys.press(action, times=3 if action.startswith("volume") else 1)
        elif action == "creative":
            self.creative.open_window()
        elif action == "library":
            if self.library_open and self.ui.clients:
                self.ui.emit({"type": "library_command", "command": "close", "by": "gesture"})
            else:
                self._open_library()
        elif action == "stop":
            self._act_stop({})
        elif action == "ask":
            result = self._act_send({"text": spec["phrase"]})
            if result and result.get("error"):
                self._toast(result["error"], "warn")
                return
        self._toast(f"{spec['name']} → {GESTURE_ACTIONS[action]}", "info")

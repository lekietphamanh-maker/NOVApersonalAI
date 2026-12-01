"""HoloKeys: a glass keyboard for an iPad or second laptop, after Ryan Meinerding's Iron Man keyboard (Mayan glyphs and
schematic symbols on bent glass, a radial fan at one end) and the neon tablet keyboard in tonythetechie's reel. The PC
serves the page over Nova Lite's paired connection; what is tapped goes into Nova's own input box here.

The fan's wedges carry the film's labels. Each one does what the owner picks in Settings: "widget:<name>" pops up a
glass panel over the keys (media, volume, look, math, Nova), "type:<text>" types into Nova's box, "key:<name>" presses
one of Nova's box keys, "page:<name>" changes the keyboard itself, and "pc:<name>" does something on this PC. A
panel's buttons send the same kinds of taps, so nothing a panel does is outside this list.
"""
from __future__ import annotations

from typing import Any

# The fan, outer ring first; a ring's first entry is its caption when the film shows one there.
RINGS: tuple[tuple[str, ...], ...] = (
    ("FILE MANAGEMENT", "NEW", "OPEN", "SAVE", "REVERT", "CLOSE"),
    ("GRAPHING", "SQ", "CDS", "RH", "D F/DX", "F(x)/DX"),
    ("EQ", "QUAD", "RCL", "TRI", "HYP", "UNIT"),
    ("SIN", "COS", "TAN", "LOG", "MODE", "ESC"),
)
CAPTIONS = ("FILE MANAGEMENT", "GRAPHING")
SEGMENTS = tuple(label for ring in RINGS for label in ring if label not in CAPTIONS) + ("KEY LAYOUT",)

# What each choice is called in Settings.
CHOICES: dict[str, str] = {
    "widget:media": "Pop-up: now playing", "widget:volume": "Pop-up: volume dial", "widget:look": "Pop-up: colours and glow",
    "widget:math": "Pop-up: math pad", "widget:nova": "Pop-up: Nova (mic, brain, stop, send)",
    "key:enter": "Send to Nova", "key:clear": "Clear Nova's box", "key:backspace": "Delete one letter",
    "key:word": "Delete one word",
    "page:theme_next": "Next colour", "page:dial_only": "Dial only (hide the keys)", "page:legends": "Glyphs / letters",
    "page:brightness": "Brightness", "page:off": "Turn the keyboard off",
    "pc:volume_up": "Volume up", "pc:volume_down": "Volume down", "pc:mute": "Mute", "pc:play_pause": "Play / pause",
    "pc:next": "Next track", "pc:previous": "Previous track", "pc:stop": "Stop Nova", "pc:mic": "Microphone on/off",
    "pc:brain": "Switch brain (this PC / online)", "pc:show": "Show Nova's window",
    "type:sin(": "Type sin(", "type:cos(": "Type cos(", "type:tan(": "Type tan(", "type:log(": "Type log(",
    "type:sqrt(": "Type sqrt(", "type:^2": "Type ^2", "type:=": "Type =", "type:/": "Type /", "type:*": "Type ×",
    "type:pi": "Type pi", "type:%": "Type %",
}
DEFAULT_DIAL: dict[str, str] = {
    **{label: "widget:nova" for label in ("NEW", "OPEN", "SAVE", "REVERT", "HYP", "ESC")},
    **{label: "widget:media" for label in ("CDS", "D F/DX", "F(x)/DX")},
    **{label: "widget:volume" for label in ("RH", "RCL")},
    **{label: "widget:look" for label in ("MODE", "UNIT")},
    **{label: "widget:math" for label in ("SIN", "COS", "TAN", "LOG", "SQ", "QUAD", "TRI", "EQ")},
    "CLOSE": "page:dial_only", "KEY LAYOUT": "page:legends",
}
THEMES = ("glass", "blue", "green", "amber", "red", "violet")
DEFAULTS: dict[str, Any] = {"theme": "glass", "legends": "glyphs", "quote": True, "flare": "normal", "dial": DEFAULT_DIAL}
BOX_KEYS = {"enter", "clear", "backspace", "word"}
SETTINGS = {"theme": set(THEMES), "legends": {"glyphs", "letters"}, "quote": {"on", "off"}, "flare": {"low", "normal", "high"}}
MAX_EVENTS = 64  # per request: what piled up while the keyboard was offline
MAX_TEXT = 200


def settings(saved: object) -> dict[str, Any]:
    """The keyboard's settings, from what was saved: anything unknown or missing falls back to the default."""
    data = saved if isinstance(saved, dict) else {}
    dial = data.get("dial") if isinstance(data.get("dial"), dict) else {}
    return {
        "theme": data.get("theme") if data.get("theme") in THEMES else DEFAULTS["theme"],
        "legends": data.get("legends") if data.get("legends") in ("glyphs", "letters") else DEFAULTS["legends"],
        "quote": data.get("quote") is not False,
        "flare": data.get("flare") if data.get("flare") in ("low", "normal", "high") else DEFAULTS["flare"],
        "dial": {label: dial.get(label) if dial.get(label) in CHOICES else DEFAULT_DIAL[label] for label in SEGMENTS},
    }


def page_config(saved: object) -> dict[str, Any]:
    """Everything the page needs to draw itself: the fan, the settings, and the readable name of each wedge's job."""
    current = settings(saved)
    return {**current, "rings": [list(ring) for ring in RINGS], "captions": list(CAPTIONS), "themes": list(THEMES),
            "titles": {label: CHOICES[action] for label, action in current["dial"].items()}}


def plan(events: object, saved: object) -> list[tuple[str, str]]:
    """What a batch of taps does, as (kind, value) steps in order: ("text", "a") and ("key", "enter") go to Nova's box,
    ("pc", "volume_up") is done on this PC, ("setting", "theme:red") is saved. Wedge taps are looked up in the owner's
    assignments (a pop-up wedge does nothing here: the page opens its panel); anything else is dropped, so the page
    can't ask the PC for an action or a setting that isn't on the list."""
    if not isinstance(events, list):
        return []
    dial = settings(saved)["dial"]
    steps: list[tuple[str, str]] = []
    for event in events[:MAX_EVENTS]:
        if not isinstance(event, dict):
            continue
        kind, value = event.get("t"), event.get("v")
        if kind == "segment" and value in dial:
            kind, _, value = dial[value].partition(":")
            if kind == "type":
                kind = "text"
        if kind == "text" and isinstance(value, str) and value:
            steps.append(("text", value[:MAX_TEXT]))
        elif kind == "key" and value in BOX_KEYS:
            steps.append(("key", value))
        elif kind == "pc" and f"pc:{value}" in CHOICES:
            steps.append(("pc", value))
        elif kind == "setting" and isinstance(value, str) and value.partition(":")[2] in SETTINGS.get(value.partition(":")[0], ()):
            steps.append(("setting", value))
    return steps

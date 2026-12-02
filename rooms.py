"""Each orbit room has a small manager: a short persona the local model wears while that room is open, and the tools
that room always keeps on hand. Nova stays the same brain — this only focuses her inside a room, so small in-room jobs
are faster and sharper. Big or cross-room work still reaches every tool through the usual keyword routing.

The persona is layered onto the local-model system prompt; the tools are added to the turn's tool set regardless of the
words used (the room is open, so its tools are always offered). Tool names here must match real tool names (see
tool_selection.CORE / GROUPS). Advance (Max) has no manager: it is its own mode.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Room:
    label: str
    persona: str
    tools: tuple[str, ...]


ROOMS: dict[str, Room] = {
    "today": Room(
        "Today",
        "Keep to the day: the brief, tasks, reminders, timers, the calendar, the weather and the time. "
        "Answer fast and practical, in one short reply.",
        ("add_task", "reminder", "set_timer", "cancel_timer", "calendar_events", "add_event",
         "find_free_time", "daily_brief", "news", "weather"),
    ),
    "brain": Room(
        "Brain",
        "Focus on the second brain: the owner's notes, the library, saved knowledge, ideas and the galaxy. "
        "Help find, link and recall what they already kept.",
        ("second_brain", "search_my_notes", "library", "knowledge_galaxy", "mind_map", "add_to_map"),
    ),
    "world": Room(
        "World",
        "Focus on places and the world: the map, routes, flights and what is above, the weather, and world and "
        "local news.",
        ("satellite_map", "route", "world", "local_news", "news", "set_location", "weather"),
    ),
    "vision": Room(
        "Vision",
        "Focus on the camera and the screen: creative mode, and reading or acting on what is on screen.",
        ("creative_mode", "screen_record"),
    ),
    "forge": Room(
        "Forge",
        "Focus on making things: the electronics bench, code, scripts and small apps.",
        ("build", "run_code", "deep_work", "reverse_engineer"),
    ),
}


def persona_note(room_id: str | None) -> str:
    """The line added to the local-model system prompt while a room is open, or "" when none is."""
    room = ROOMS.get(room_id or "")
    if room is None:
        return ""
    return (f"\n\nYou are in the {room.label} room. {room.persona} "
            "The owner can still ask for anything; when the job is bigger than this room, use whatever tool it needs.")


def tool_names(room_id: str | None) -> tuple[str, ...]:
    """The tools the open room always keeps on hand (empty when no room is open)."""
    room = ROOMS.get(room_id or "")
    return room.tools if room else ()

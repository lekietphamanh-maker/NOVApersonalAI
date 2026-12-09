"""Spots a stuck tool loop: the same call three times, an A-B-A-B or A-B-C-A-B-C cycle, or one polling tool called
past its budget. The same step a third time in a row is refused at once; a cycle or an over-budget poll is warned
about the first time and refused the second.

Ported from OpenJarvis agents/loop_guard.py (Apache-2.0): the hashed identical-call count, the ping-pong window and
warn-before-block. Replaces agent.RepeatedStep, which only caught the same screen step three times in a row.
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from typing import Any

MAX_IDENTICAL_CALLS = 3  # in a row
PING_PONG_WINDOW = 6
# Tools that are fine to repeat (each look or scroll can change something), but not forever: a budget per turn instead.
POLLING_TOOLS = {"scroll": 25, "read_screen_text": 20, "point_at": 10, "weather": 3, "calendar_events": 4,
                 "list_unread_mail": 3}
STUCK = ("This step was refused: it repeats what was already tried ({why}). The screen or the result isn't changing. "
         "Try a different way, or tell the owner what is in the way.")
WARNING = "Careful: {why}. If it didn't work, it won't work by repeating it; try another way or tell the owner."


class LoopGuard:
    """One per turn."""

    def __init__(self) -> None:
        self.last_call = ""
        self.in_a_row = 0
        self.per_tool: dict[str, int] = {}
        self.recent: deque[str] = deque(maxlen=PING_PONG_WINDOW)  # calls (tool and arguments), so a form isn't a loop
        self.warned: set[str] = set()

    def check(self, tool: str, arguments: Any) -> str:
        """"" to go ahead; otherwise text for the brain. A warning still runs the step; a refusal (the pattern seen
        again after its warning) doesn't."""
        why, key = self._pattern(tool, arguments)
        if not why:
            return ""
        if key in self.warned or key.startswith("same:"):  # the same step a third time in a row isn't run at all
            return STUCK.format(why=why)
        self.warned.add(key)
        return WARNING.format(why=why)

    def refuses(self, verdict: str) -> bool:
        return verdict.startswith("This step was refused")

    def _pattern(self, tool: str, arguments: Any) -> tuple[str, str]:
        call = hashlib.sha256(f"{tool}:{json.dumps(arguments, sort_keys=True, default=str)}".encode()).hexdigest()[:16]
        self.in_a_row = self.in_a_row + 1 if call == self.last_call else 1
        self.last_call = call
        self.recent.append(call)
        self.per_tool[tool] = self.per_tool.get(tool, 0) + 1
        budget = POLLING_TOOLS.get(tool)
        if budget is not None:
            return (f"{tool.replace('_', ' ')} more than {budget} times", f"poll:{tool}") if self.per_tool[tool] > budget else ("", "")
        if self.in_a_row >= MAX_IDENTICAL_CALLS:
            return f"the same {tool.replace('_', ' ')} {self.in_a_row} times in a row", f"same:{call}"
        if self._cycling():
            return "going back and forth between the same steps", "cycle"
        return "", ""

    def _cycling(self) -> bool:
        calls = list(self.recent)
        for period in (2, 3):
            tail = calls[-period * 2:]
            if len(tail) == period * 2 and len(set(tail)) > 1 and all(tail[i] == tail[i % period] for i in range(len(tail))):
                return True
        return False

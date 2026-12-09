"""Execute guard (the mercury-agent idea): a turn that was asked to *do* something can't end with talk only.

When the request is an order ("open Notepad", "add milk to my list") and the brain answers with words and no tool,
Nova sends it back to work, up to EXECUTE_NUDGES times. A reply that says why it can't, or asks the owner something,
counts as an answer. After the last nudge Nova asks the owner instead of pretending it was done.
"""

from __future__ import annotations

import re

EXECUTE_NUDGES = 2
NUDGE = ("You were asked to do this, not to describe it. Use your tools now to do it. "
         "If you truly can't, say plainly why in one sentence.")
GAVE_UP = " I haven't actually done it yet. Should I try again?"

_ORDER = re.compile(
    r"(?:^|[\n.!?]\s*)(?:(?:please|nova|hey nova|can you|could you|would you|go ahead and)[,\s]+)*"
    r"(open|click|double[- ]click|type|press|go to|install|uninstall|close|scroll|fill( in| out)?|start|launch|run|"
    r"play|pause|turn (on|off)|switch|set|add|create|make|save|move|rename|download|book|draft|put|show|"
    r"mở|bấm|bật|tắt)\b",
    re.IGNORECASE)
_SAYS_WHY_OR_ASKS = re.compile(
    r"\b(can'?t|cannot|couldn'?t|unable|not able|won'?t|isn'?t (available|possible|installed)|don'?t have|"
    r"which (one|file|app|window)|do you (want|mean)|should i|would you like)\b|\?\s*$",
    re.IGNORECASE)


def wants_action(request: str) -> bool:
    return bool(_ORDER.search(request or ""))


def stalled(request: str, reply: str, tools_ran: bool) -> bool:
    """True when an order was answered with words alone: no tool ran, and the reply neither explains nor asks."""
    return not tools_ran and wants_action(request) and not _SAYS_WHY_OR_ASKS.search(reply or "")

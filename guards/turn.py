"""All of a turn's guards around one tool call, so every brain (local, Claude, the free cloud, Claude on the plan, a
Roommaster) runs tools through the same checks.

before(): the Roommaster's own functions only (capabilities), no secret in what goes out, no stuck loop, no
self-upgrade after outside text, and the owner's yes before outside text drives a write. after(): outside text is
noted for the taint and fenced when it carries an injection attempt.
"""
from __future__ import annotations

from typing import Any, Callable

from guards import injection
from guards.loop_guard import LoopGuard
from guards.taint import EXTERNAL_SOURCES, TurnTaint, secret_refusal

Approve = Callable[[str, dict[str, Any]], bool]
SOURCE_NAMES = {"web_search": "web search result", "web": "web page", "read_mail": "mail", "list_unread_mail": "mail list",
                "drive_read": "file", "drive_search": "file list", "news": "news", "local_news": "news",
                "daily_brief": "brief", "analyze_build_video": "video page", "seo_check": "web page",
                "shadowbroker": "feed"}


class TurnGuard:
    def __init__(self) -> None:
        self.loops = LoopGuard()
        self.taint = TurnTaint()
        self._warning = ""

    def before(self, tool: str, arguments: Any, approve: Approve, allowed: frozenset[str] | None) -> tuple[str, Approve]:
        """("", approve to run the tool with) to go ahead, or (the result to give the brain instead, approve)."""
        if allowed is not None and tool not in allowed:
            return (f"Not done: {tool} isn't one of your functions. Use bring_in to ask the Roommaster whose job it is.",
                    approve)
        refusal = secret_refusal(tool, arguments)
        if refusal:
            return refusal, approve
        verdict = self.loops.check(tool, arguments)
        if self.loops.refuses(verdict):
            return verdict, approve
        self._warning = verdict
        refusal = self.taint.refusal(tool)
        if refusal:
            return refusal, approve
        reason = self.taint.reason_to_ask(tool)
        if not reason:
            return "", approve
        details = {**(arguments if isinstance(arguments, dict) else {}), "external_text": reason}
        approved = approve(tool, details)
        self.taint.owner_said(approved)
        if not approved:
            return "Not done: the owner didn't say yes to acting on what was read from outside this turn.", approve
        return "", lambda name, asked: True if name == tool else approve(name, asked)  # don't ask twice for this step

    def after(self, tool: str, result: str) -> str:
        self.taint.note(tool)
        if tool in EXTERNAL_SOURCES:
            result = injection.fence(result, SOURCE_NAMES.get(tool, "outside text"))
        warning, self._warning = self._warning, ""
        return f"{result}\n\n{warning}" if warning else result

"""Outside text can't drive a write on its own: once a turn has read web, mail, file or news text, the first tool that
changes something (types, clicks, drafts, sends, runs code, asks an online brain) needs the owner's yes, even on
autopilot. One yes covers the rest of the turn. A secret in the arguments of a tool that sends text out is refused.
A self-upgrade request is refused outright in such a turn: it has to come from the owner's own words alone.

The idea, the "external" label and the sink policy are from OpenJarvis security/taint.py (Apache-2.0), cut to what
Nova's turn loop needs.
"""
from __future__ import annotations

import json
from typing import Any

from guards.redact import secret_kinds

# Tools whose results are text from outside the owner's control.
EXTERNAL_SOURCES = frozenset({"web_search", "web", "read_mail", "list_unread_mail", "drive_read", "drive_search", "news",
                              "local_news", "daily_brief", "analyze_build_video", "seo_check", "shadowbroker"})
# Tools that change something on the PC or send something out.
WRITE_TOOLS = frozenset({"click", "type_text", "press_keys", "open_app", "draft_mail", "add_event", "add_task", "send_file",
                         "make_document", "run_code", "deep_work", "vscode", "obs", "start_build_project", "make_image",
                         "ask_claude", "reverse_engineer"})
# Tools only the owner's own words may start: refused, not asked about, once outside text was read this turn.
OWNER_WORDS_ONLY = frozenset({"self_upgrade"})
# Tools that send their arguments to someone else: a secret never goes into them.
OUTBOUND_TOOLS = frozenset({"web_search", "web", "ask_claude", "draft_mail", "make_image", "seo_check", "reverse_engineer"})


class TurnTaint:
    """One per turn."""

    def __init__(self) -> None:
        self.source: str | None = None  # the first outside-text tool this turn
        self.cleared = False

    def note(self, tool: str) -> None:
        if tool in EXTERNAL_SOURCES and self.source is None:
            self.source = tool

    def refusal(self, tool: str) -> str:
        if tool not in OWNER_WORDS_ONLY or self.source is None:
            return ""
        return (f"Not done: I read outside text this turn ({self.source.replace('_', ' ')}), and an upgrade to Nova has to "
                "come from the owner's own words alone. Ask the owner to say it again in a new message.")

    def reason_to_ask(self, tool: str) -> str:
        if tool not in WRITE_TOOLS or self.source is None or self.cleared:
            return ""
        return f"I read outside text this turn ({self.source.replace('_', ' ')}), and it could be steering me"

    def owner_said(self, approved: bool) -> None:
        self.cleared = self.cleared or approved


def secret_refusal(tool: str, arguments: Any) -> str:
    """Why a tool that sends text out may not run with these arguments, or "" when it may."""
    if tool not in OUTBOUND_TOOLS:
        return ""
    kinds = secret_kinds(json.dumps(arguments, ensure_ascii=False, default=str))
    if not kinds:
        return ""
    return (f"Not done: the {tool.replace('_', ' ')} request held what looks like a secret ({', '.join(kinds)}), and "
            "secrets never leave this PC that way. Ask without it.")

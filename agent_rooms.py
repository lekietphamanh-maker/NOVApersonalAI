"""Roommaster turns for the Agent: who is answering, their brain and notebook, bringing in a helper and
linked rooms on a shared board. A mixin for agent.Agent."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterator

import roommasters
from roommasters import RoomMemory
from tools import BRING_IN_TOOL, NOTEBOOK_TOOL, SCREEN_TOOLS
from agent_prompts import SCREEN_MARKER

ROOM_STEP_CHARS = 160  # one line of a Roommaster's mind stream on screen


class RoomTurns:
    @contextmanager
    def _as_roommaster(self, room: str | None, muted: bool = False, linked: tuple[str, ...] = ()) -> Iterator[None]:
        """This turn belongs to that Roommaster: its own thread, brain and voice; Nova's own when room is None. The
        previous state comes back afterwards, so a Roommaster can bring another in mid-turn."""
        saved = (self.turn_room, self._linked, self.memory, self.model, self.cloud, self.free_cloud, self.auto_route,
                 self.on_text, self.edge0)
        try:
            self.turn_room, self._linked = room, linked
            if room is not None:
                base = self.memory.base if isinstance(self.memory, RoomMemory) else self.memory
                self.memory = RoomMemory(base, room, muted)
                self._use_room_brain(self.room_brains.get(room, roommasters.RoomBrain()))
            if muted:
                self.on_text = None  # a helper's work goes on the board; only the lead speaks to the owner
            yield
        finally:
            (self.turn_room, self._linked, self.memory, self.model, self.cloud, self.free_cloud, self.auto_route,
             self.on_text, self.edge0) = saved

    def _use_room_brain(self, brain: roommasters.RoomBrain) -> None:
        if brain.model:
            self.model, self.edge0 = brain.model, None  # the model this Roommaster was given, on Ollama
        if brain.mode == "local":
            self.cloud, self.free_cloud, self.auto_route = None, None, False
        elif brain.mode in ("auto", "online"):
            self.cloud = self.online_brains.get(brain.online, self.cloud) if brain.online else self.cloud
            self.auto_route = brain.mode == "auto"

    def _announce(self, event: dict[str, Any]) -> None:
        if self.on_room is not None:
            try:
                self.on_room(event)
            except Exception:
                pass  # the HUD is a view: a failed update never stops the answer

    def _step(self, tool: str, result: str) -> None:
        """What a Roommaster is doing, for its mind stream on screen."""
        self._announce({"type": "room_step", "id": self.turn_room, "tool": tool,
                        "text": " ".join(str(result or "").split())[:ROOM_STEP_CHARS]})

    def _notebook(self) -> roommasters.Notebook | None:
        vault = getattr(self.priming, "vault", None)
        return roommasters.Notebook(vault, self.turn_room) if vault is not None and self.turn_room else None

    def _roommaster_prompt(self, local: bool) -> str:
        """Who is answering. The notebook is the owner's data: only the brain on this PC reads it."""
        if self.turn_room is None:
            return roommasters.home_note() if self.delegate_rooms or self.active_link else ""
        text = roommasters.persona(self.turn_room, self._linked)
        return text + (roommasters.notebook_prompt(self._notebook()) if local else "")

    def _room_tools(self) -> list[dict[str, Any]]:
        offered = [BRING_IN_TOOL] if not self._helping and (self.turn_room is not None or self.delegate_rooms) else []
        return offered + ([NOTEBOOK_TOOL] if self._notebook() is not None else [])

    def _room_scope(self) -> frozenset[str] | None:
        """What a Roommaster may run (its own functions and the shared ones), checked again at run time: a model can
        name a tool it wasn't offered. None for Nova herself."""
        return None if self.turn_room is None else self._allowed_tools() | {"notebook", "bring_in"}

    def _allowed_tools(self) -> frozenset[str]:
        allowed = roommasters.scope(self.turn_room)
        if self.turn_room == "vision":
            allowed |= {tool["function"]["name"] for tool in SCREEN_TOOLS}
        return allowed

    def _bring_in(self, who: str, request: str, approve_tool: Callable[[str, dict[str, Any]], bool],
                  cancel: Any = None) -> str:
        """bring_in: another Roommaster does its part with its own functions; the caller gets the result. They stay
        linked on the owner's screen until the link ends."""
        helper = roommasters.room_named(who)
        if self._helping:
            return "You are helping on a link: do your own part; the lead brings others in."
        if helper is None:
            return f"There is no Roommaster called {who}. They are: {roommasters.roster()}."
        if helper == self.turn_room:
            return "That's you: do it with your own functions."
        lead = self.turn_room
        current = self.active_link
        if current is None or current.lead != lead:
            current = roommasters.LinkRequest(lead, (), request)
        if helper not in current.helpers:
            current = roommasters.LinkRequest(lead, (*current.helpers, helper)[-roommasters.MAX_LINK_HELPERS:], request)
            self.active_link = current
            self._announce({"type": "link_start", "lead": lead, "helpers": list(current.helpers)})
        post = self._helper_post(helper, lead, request, [], approve_tool, cancel)
        return roommasters.board_text([(helper, post)])

    def _helper_post(self, helper: str, lead: str | None, request: str, board: list[tuple[str, str]],
                     approve_tool: Callable[[str, dict[str, Any]], bool], cancel: Any) -> str:
        self._announce({"type": "link_post", "id": helper, "state": "working"})
        saved = (self.turn_stats, self._private, self._mail_online, self._fallback, self._think_now)
        self._helping = True
        try:
            with self._as_roommaster(helper, muted=True, linked=tuple(r for r in (lead,) if r)):
                post = self._turn(roommasters.helper_prompt(helper, lead, request, board), approve_tool, None, cancel)
        except Exception as problem:  # a helper that fails leaves a note on the board; the lead still answers
            post = f"couldn't do its part ({problem})"
        finally:
            (self.turn_stats, self._private, self._mail_online, self._fallback, self._think_now) = saved
            self._helping = False
        post = " ".join(post.split())[:roommasters.BOARD_POST_CHARS]
        self._announce({"type": "link_post", "id": helper, "state": "posted", "text": post,
                        "say": roommasters.handoff_line(helper, post)})
        return post

    def _start_link(self, link: roommasters.LinkRequest, approve_tool: Callable[[str, dict[str, Any]], bool],
                    cancel: Any) -> str:
        self.active_link = link
        self._announce({"type": "link_start", "lead": link.lead, "helpers": list(link.helpers)})
        if not link.request:
            greeting = roommasters.link_greeting(link)
            with self._as_roommaster(link.lead, linked=link.helpers):
                self.memory.save_message({"role": "assistant", "content": greeting, "brain": "link"})
            return greeting
        return self._link_turn(link, link.request, approve_tool, cancel)

    def _link_turn(self, link: roommasters.LinkRequest, prompt: str, approve_tool: Callable[[str, dict[str, Any]], bool],
                   cancel: Any) -> str:
        """Each helper does its part and posts it on the board; then the lead answers the owner from the board."""
        said = prompt.split(SCREEN_MARKER)[0].strip()
        board: list[tuple[str, str]] = []
        for helper in link.helpers:
            if cancel is not None and cancel.is_set():
                return "Stopped. Nothing more will be done."
            board.append((helper, self._helper_post(helper, link.lead, said, board, approve_tool, cancel)))
        with self._as_roommaster(link.lead, linked=link.helpers):
            self._announce({"type": "room_turn", "id": link.lead, "how": "link"})
            return self._turn(roommasters.lead_prompt(said, board), approve_tool, None, cancel)

    def _end_link(self) -> str:
        link, self.active_link = self.active_link, None
        self._announce({"type": "link_end"})
        names = " and ".join(roommasters.agent_name(room) for room in link.helpers) if link else "everyone"
        return f"Link closed. Thanks, {names}."

    def end_link(self) -> None:
        """The HUD's close button."""
        if self.active_link is not None:
            self._end_link()

"""Self-upgrades on the PC Nova runs on: the owner's request goes to the workshop PC through the shared folder, and
once it's built Nova asks install or discard: out loud (or in a pop-up) the first time she's free, and with Install
and Discard buttons in the Changes tab and in Telegram until it's answered. A mixin for AlfredApp; self_upgrade.py has
the files.

Every answer goes through the approval queue, so only the owner's hand counts, and it's tied to the exact commit the
owner was shown. Self-coding can't edit this file (nosa_judges.OFF_LIMITS).
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import self_upgrade
from guards.approvals import OWNER_HANDS
from nova_log import LOG

LOOK_SECONDS = 30
FIRST_LOOK_SECONDS = 20
NOVA_FOLDER = Path(__file__).resolve().parent
TOLD_FILE = "upgrades_told.json"
HAND_WORDS = {"voice": "out loud", "key": "with the yes/no key", "popup": "on screen", "phone": "from your phone",
              "telegram": "in Telegram", "terminal": "in the terminal"}


class UpgradeActions:
    def _start_upgrades(self, data_dir: Path) -> None:
        """From AlfredApp.__init__: the tool's service, Telegram's buttons, and the first look for workshop reports."""
        self.upgrades_offered: set[str] = set()  # asked about in Telegram and the Changes tab during this run
        self.upgrades_asked: set[str] = set()  # asked out loud (or in a pop-up) during this run
        self.upgrades_told = self_upgrade.Told(data_dir / TOLD_FILE)  # failures already told, across restarts
        self.upgrade_answer_lock = threading.Lock()  # the first answer wins, however many places it can come from
        self.upgrade_look: threading.Thread | None = None  # one look at a time (a question can hold one for minutes)
        self.upgrade_spoken: tuple[str, dict[str, Any]] | None = None  # (upgrade id, ticket) while asked out loud
        self.agent.self_upgrade = self._request_upgrade
        self.telegram.on_upgrade = lambda upgrade, install: self._answer_upgrade(upgrade, install, "telegram")
        self.root.after(FIRST_LOOK_SECONDS * 1000, self._look_for_upgrades)

    def _request_upgrade(self, words: str) -> str:
        shared = self._shared_folder()
        if shared is None:
            return ("Not sent: upgrades travel through the folder you share with your other PC. Turn on Settings → "
                    "Share with my other PC on both PCs, then ask again.")
        base = self_upgrade.live_commit(NOVA_FOLDER)
        if not base:
            return "Not sent: this Nova isn't running from a git checkout, so an upgrade couldn't go in here."
        entry = self_upgrade.request(shared, self.pc, words, base)
        return ("On it. It's on its way to your workshop PC, where Claude Code builds it and every check runs; I'll "
                f"ask you before anything installs. (Upgrade {entry['id']})")

    def _look_for_upgrades(self) -> None:
        """Every LOOK_SECONDS while sharing is on: news from the workshop PC."""
        if self.closing:
            return
        self.root.after(LOOK_SECONDS * 1000, self._look_for_upgrades)
        shared = self._shared_folder()
        if shared is not None and not (self.upgrade_look is not None and self.upgrade_look.is_alive()):
            self.upgrade_look = threading.Thread(target=self._take_upgrade_news, args=(shared,), name="NovaUpgrades",
                                                 daemon=True)
            self.upgrade_look.start()

    def _take_upgrade_news(self, shared: Path) -> None:
        try:
            reports = self_upgrade.outcomes(shared, self.pc)
            waiting = self_upgrade.waiting(shared, self.pc)
        except OSError as exc:  # the shared folder is on a drive that's gone, a file is locked by the sync tool...
            LOG.warning("couldn't read the self-upgrade folder: %s", exc)
            return
        waiting_ids = {report["id"] for report in waiting}
        for report in reports:
            if report["id"] not in waiting_ids and not report.get("passed") and report["id"] not in self.upgrades_told:
                self.upgrades_told.add(report["id"])
                self._say_upgrade_news(self_upgrade.failure_line(report), "warn")
        for report in waiting:
            if report["id"] not in self.upgrades_offered:
                self.upgrades_offered.add(report["id"])
                self._offer_upgrade(report)
            if report["id"] not in self.upgrades_asked:
                self._ask_about_upgrade(shared, report)

    def _say_upgrade_news(self, text: str, tone: str) -> None:
        self.events.put(("toast", (text, tone)))
        try:
            self.telegram.send_to_owner(text)
        except Exception as exc:  # noqa: BLE001 - Telegram is one of the places it shows, not the only one
            LOG.warning("couldn't send self-upgrade news to Telegram: %s", exc)

    def _offer_upgrade(self, report: dict[str, Any]) -> None:
        question = self_upgrade.question(report)
        self.events.put(("toast", (f"{question} Answer in Memo's Library → Changes, or in Telegram.", "info")))
        try:
            self.telegram.offer_upgrade(report["id"], question)
        except Exception as exc:  # noqa: BLE001 - the Changes tab still has the buttons
            LOG.warning("couldn't offer the upgrade in Telegram: %s", exc)

    def _ask_about_upgrade(self, shared: Path, report: dict[str, Any]) -> None:
        """Once, when Nova is free (no turn running): asked like any other question, answered by voice, key or pop-up."""
        if not self.agent_lock.acquire(blocking=False):
            return  # busy: the next look tries again
        try:
            self.upgrades_asked.add(report["id"])
            self.turn_cancel.clear()
            question = self_upgrade.question(report)
            self.voice.say(question)  # before the question opens, as in AlfredApp._ask_and_wait
            self._set_voice_state(self._question_hint(), "warn")
            ticket = self.approvals.open("self_upgrade", question, "desktop")
            by_voice = bool(self.settings.get("ask_by_voice", True))
            if not by_voice:
                self.events.put(("approval_open", {"id": ticket["id"], "title": "Install this upgrade?", "body": question}))
            self.upgrade_spoken = (report["id"], ticket)
            try:  # a tap saved just before upgrade_spoken was set couldn't end this question, so look once
                if not self_upgrade.file_for(shared, "answers", report["id"]).exists():
                    self._wait_for_answer(ticket["event"], by_voice)
            finally:
                self.upgrade_spoken = None
            self.approvals.close(ticket)
            if not by_voice:
                self.events.put(("approval_closed", ticket["id"]))
            if ticket["event"].is_set() and ticket["by"] in OWNER_HANDS:
                self.voice.say(self._record_upgrade_answer(shared, report["id"], bool(ticket["approved"]), ticket["by"])[1])
            self._set_idle_voice()
        finally:
            self.agent_lock.release()

    def _answer_upgrade(self, upgrade: str, install: bool, by: str) -> str:
        """A tap on Install or Discard (Telegram, the Changes tab): the approval queue checks the hand first."""
        shared = self._shared_folder()
        if shared is None:
            return "Sharing with your other PC is off here, so the answer can't reach the upgrade."
        report = next((item for item in self_upgrade.waiting(shared, self.pc) if item["id"] == upgrade), None)
        if report is None:
            return _answered_already(shared, upgrade)
        ticket = self.approvals.open("self_upgrade", self_upgrade.question(report), "upgrade")
        accepted = self.approvals.answer(ticket["id"], install, by)
        self.approvals.close(ticket)
        if not accepted:
            return "Only you can answer that."
        saved, reply = self._record_upgrade_answer(shared, upgrade, install, by)
        spoken = self.upgrade_spoken
        if saved and spoken is not None and spoken[0] == upgrade:
            # the question Nova is asking out loud ends with the answer the owner just tapped, instead of timing out
            # into "No answer, so I didn't do it."
            self.approvals.answer(spoken[1]["id"], install, by)
        return reply

    def _record_upgrade_answer(self, shared: Path, upgrade: str, install: bool, by: str) -> tuple[bool, str]:
        """(whether this answer is the one saved, what to tell the owner). The first answer wins."""
        with self.upgrade_answer_lock:
            report = next((item for item in self_upgrade.waiting(shared, self.pc) if item["id"] == upgrade), None)
            if report is not None:
                self_upgrade.record_answer(shared, self.pc, report, install, by)
        if report is None:
            return False, _answered_already(shared, upgrade)
        words = str(report.get("words"))[:80]
        if install:
            return True, f"Approved: {words}. Nothing has changed yet; it goes in at the install step."
        return True, f"Discarded: {words}. Nothing changed."

    def _act_upgrade_answer(self, args: dict[str, Any]) -> dict[str, Any]:
        """The Install and Discard buttons in the Changes tab."""
        return {"ok": True, "message": self._answer_upgrade(str(args.get("id") or ""), args.get("install") is True, "popup")}


def _answered_already(shared: Path, upgrade: str) -> str:
    answer = self_upgrade.read(self_upgrade.file_for(shared, "answers", upgrade))
    if answer is None:
        return "That upgrade isn't waiting for an answer any more."
    hand = HAND_WORDS.get(str(answer.get("by")))
    chosen = "install it" if answer.get("install") is True else "discard it"
    return f"That upgrade was already answered{f' {hand}' if hand else ''}: {chosen}."

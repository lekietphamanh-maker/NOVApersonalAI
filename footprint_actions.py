"""Max Footprint wired into Nova: the owner's identifiers (Settings), the self-audit and the person search (Max →
Footprint), the cases on this PC and the report in the Library. A mixin for AlfredApp; the searching is footprint.py.

Gate: Max mode on, and the BugHunter consent (given for BugHunter, or once here with the same terms). Only the owner
starts a search, from the Footprint screen: it is not a tool, so no Roommaster or brain can start one.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

import bughunter
import footprint
from atomic_file import atomic_write

MAX_IDS = 8
MAX_CASES = 50
CONSENT_TEXT = (
    "Footprint checks public sources only: Sherlock's list of 400+ sites, breach names and dates from XposedOrNot, "
    "Gravatar, the Wayback Machine and, for domains and IPs you own or are authorized to check, DNS, RDAP, crt.sh, "
    "Shodan InternetDB and DNS blocklists.\n\n"
    "It never finds home addresses or live locations, never watches anyone over time, never shows leaked data, never "
    "works out who owns a phone number, and stops if the profiles point to a child. A person search runs only when you "
    "start it, with the reason you pick kept in the case. Everything stays on this PC.\n\n"
    "By continuing you confirm you will use it only on yourself, on targets you are authorized to check, and for the "
    "lawful reason you pick each time.")


def _clean_list(values: Any, limit: int = MAX_IDS) -> list[str]:
    items = values if isinstance(values, list) else re.split(r"[,\n]", str(values or ""))
    return list(dict.fromkeys(" ".join(str(item).split())[:120] for item in items if str(item).strip()))[:limit]


class FootprintActions:
    settings: dict[str, Any]
    _footprint_busy = threading.Lock()

    def _footprint_folder(self) -> Path:
        return self._data_folder() / "footprint"

    def _footprint_ids(self) -> dict[str, Any]:
        saved = self.settings.get("footprint") or {}
        return {key: _clean_list(saved.get(key)) for key in ("usernames", "emails", "phones", "domains")} | {
            "authorized": bool(saved.get("authorized"))}

    def _act_footprint_ids(self, args: dict[str, Any]) -> dict[str, Any]:
        """Settings → Footprint: the owner's own usernames, emails, phone numbers and the domains/IPs they may check."""
        ids = {key: _clean_list(args.get(key)) for key in ("usernames", "emails", "phones", "domains")}
        ids["authorized"] = bool(args.get("authorized")) and bool(ids["domains"])
        self._save_setting("footprint", ids)
        self._update(settings={"footprint": ids})
        return {"ok": True, "footprint": ids}

    def _footprint_gate(self, args: dict[str, Any]) -> dict[str, Any] | None:
        if not self.settings.get("advance"):
            return {"ok": False, "error": "Footprint is part of Max mode. Turn Max mode on first."}
        consented = self.settings.get("footprint_consent") or bughunter.state(
            self._bughunter_root(), self._skills_home()).authorized
        if consented:
            return None
        if not args.get("confirmed"):
            return {"ok": False, "confirm": "Use Max Footprint?", "text": CONSENT_TEXT}
        self._save_setting("footprint_consent", True)
        return None

    def _footprint_sites(self) -> dict[str, dict[str, Any]]:
        return footprint.load_sites(self._footprint_folder() / "sherlock-sites.json")

    def _act_footprint_state(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "cases": self._footprint_cases(), "ids": self._footprint_ids(), "purposes": footprint.PURPOSES,
                "max": bool(self.settings.get("advance")), "busy": self._footprint_busy.locked()}

    def _act_footprint_self(self, args: dict[str, Any]) -> dict[str, Any]:
        if blocked := self._footprint_gate(args):
            return blocked
        ids = self._footprint_ids()
        if not any(ids[key] for key in ("usernames", "emails", "phones", "domains")):
            return {"ok": False, "error": "Add your usernames, emails, phone or domains in Settings → Footprint first."}
        return self._footprint_start(lambda progress: footprint.self_audit(
            ids, self._footprint_sites() if ids["usernames"] else {}, owner_name=str(self.settings.get("owner_name") or ""),
            progress=progress))

    def _act_footprint_person(self, args: dict[str, Any]) -> dict[str, Any]:
        if blocked := self._footprint_gate(args):
            return blocked
        text, purpose = " ".join(str(args.get("text") or "").split())[:120], str(args.get("purpose") or "")
        try:
            kind = footprint.kind_of(text)
            if purpose not in footprint.PURPOSES:
                raise footprint.Refused("Pick why you are searching first; it is kept with the case.")
        except footprint.Refused as exc:
            return {"ok": False, "error": str(exc)}
        return self._footprint_start(lambda progress: footprint.person_search(
            text, purpose, self._footprint_sites() if kind != "phone" else {}, progress=progress))

    def _footprint_start(self, search: Any) -> dict[str, Any]:
        if not self._footprint_busy.acquire(blocking=False):
            return {"ok": False, "error": "A Footprint search is already running."}

        def work() -> None:
            try:
                result = search(lambda text: self.ui.emit({"type": "footprint", "stage": "progress", "text": text}))
                case = self._footprint_save(result)
                self.ui.emit({"type": "footprint", "stage": "done", "case": case})
            except Exception as exc:  # a site list or source that failed: say it, keep Nova running
                self.ui.emit({"type": "footprint", "stage": "failed", "text": f"Footprint stopped: {exc}"})
            finally:
                self._footprint_busy.release()
        threading.Thread(target=work, name="NovaFootprint", daemon=True).start()
        return {"ok": True}

    def _footprint_save(self, result: footprint.Result) -> dict[str, Any]:
        folder = self._footprint_folder() / "cases"
        folder.mkdir(parents=True, exist_ok=True)
        case = {"id": time.strftime("%Y%m%d-%H%M%S"), **result.as_dict()}
        atomic_write(folder / f"{case['id']}.json", json.dumps(case, indent=1))
        for old in sorted(folder.glob("*.json"))[:-MAX_CASES]:
            old.unlink(missing_ok=True)
        title = ("Footprint self-audit " if result.kind == "self" else "Footprint case ") + case["id"]
        self._filer("Security")(title, footprint.report(result))
        return case

    def _footprint_cases(self) -> list[dict[str, Any]]:
        folder = self._footprint_folder() / "cases"
        cases = []
        for path in sorted(folder.glob("*.json"), reverse=True) if folder.is_dir() else []:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            cases.append({"id": path.stem, "kind": data.get("kind"), "subject": data.get("subject"),
                          "purpose": data.get("purpose"), "when": data.get("when"), "stopped": bool(data.get("stopped")),
                          "accounts": len(data.get("accounts") or [])})
        return cases

    def _act_footprint_case(self, args: dict[str, Any]) -> dict[str, Any]:
        path = self._footprint_folder() / "cases" / f"{re.sub(r'[^0-9-]', '', str(args.get('id') or ''))}.json"
        if not path.is_file():
            return {"ok": False, "error": "That case is gone."}
        return {"ok": True, "case": {"id": path.stem, **json.loads(path.read_text(encoding="utf-8"))}}

    def _act_footprint_delete(self, args: dict[str, Any]) -> dict[str, Any]:
        path = self._footprint_folder() / "cases" / f"{re.sub(r'[^0-9-]', '', str(args.get('id') or ''))}.json"
        path.unlink(missing_ok=True)
        return {"ok": True, "cases": self._footprint_cases()}


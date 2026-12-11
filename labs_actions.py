"""Discover (GitHub projects, studied read-only), REA, and the Rea and Shannon screens. A mixin for AlfredApp."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable

import app_window
import discover as discovery
import engagement
import rea_fit
import reverse_engineering
import shannon_runner
import skills as skill_notes
from nova_log import LOG


class LabsActions:
    # ---------- Discover: GitHub projects the owner might like (studied read-only; code installed only after asking the owner) ----------

    def _discover_state(self, **changes: Any) -> dict[str, Any]:
        history = self.discover.history()
        return {"items": self.discover_items, "offers": self.skill_offers, "token": discovery.stored_token() is not None,
                "username": str(self.settings.get("github_user") or ""), "added": len(history["accepted"]),
                "skipped": len(history["rejected"]), "studying": list(self.discover_studies.values()),
                "claude_code": self.deep_work.available, "reverse_on": bool(self.settings.get("reverse_on")),
                "reverse_problem": self.reverse.problem() if self.settings.get("reverse_on") else "", **changes}

    def _act_discover_refresh(self, args: dict[str, Any]) -> None:
        def work() -> None:
            self._update(discover=self._discover_state(busy=True, status="Asking GitHub…"))
            try:
                self.discover_items = self.discover.suggestions(list(self.settings.get("interests") or []),
                                                                str(self.settings.get("github_user") or ""), bool(args.get("force")))
                status = "" if self.discover_items else "Nothing new right now: add interests in Settings → Daily brief."
            except discovery.DiscoverError as exc:
                status = f"Discover: {exc}."
            self._update(discover=self._discover_state(busy=False, status=status))
        threading.Thread(target=work, name="NovaDiscover", daemon=True).start()

    def _discover_item(self, repo: str) -> dict[str, Any] | None:
        return next((item for item in self.discover_items if item["repo"] == repo), None)

    def _act_discover_add(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """Pins the repo to its current commit, records its license, and has Claude Code study it (read-only)."""
        item = self._discover_item(str(args.get("repo", "")))
        if item is None:
            return {"ok": False, "error": "That suggestion is gone: refresh Discover."}
        if not self.deep_work.available:
            return {"ok": False, "error": "Studying a project needs Claude Code on this PC (claude.com/product/claude-code)."}

        def work() -> None:
            try:
                pinned = self.discover.pin(item)
            except discovery.DiscoverError as exc:
                self._toast(f"Discover: {exc}.", "error")
                return
            self.discover.decide(pinned, added=True)
            self.discover_items = [entry for entry in self.discover_items if entry["repo"] != pinned["repo"]]
            title = f"Discover {pinned['repo'].replace('/', ' ')}"[:80]  # Claude Code's job titles are cut at 80
            self.discover_studies[title] = pinned["repo"]
            self.deep_work.start(title, discovery.study_task(pinned))
            self._toast(f"Claude Code is studying {pinned['repo']} at {pinned['sha'][:7]} "
                        f"({pinned['license'] or 'no license stated'}). Nothing is installed.", "info")
            self._update(discover=self._discover_state())
        threading.Thread(target=work, name="NovaDiscoverAdd", daemon=True).start()
        return None

    def _act_discover_skip(self, args: dict[str, Any]) -> None:
        item = self._discover_item(str(args.get("repo", "")))
        if item is not None:
            self.discover.decide(item, added=False)
            self.discover_items = [entry for entry in self.discover_items if entry["repo"] != item["repo"]]
        self._update(discover=self._discover_state())

    def _act_discover_settings(self, args: dict[str, Any]) -> dict[str, Any] | None:
        if "username" in args:
            name = str(args.get("username") or "").strip().lstrip("@")
            if name and not discovery.USER_NAME.match(name):
                return {"ok": False, "error": "That isn't a GitHub username."}
            self._save_setting("github_user", name)
        if args.get("token"):
            try:
                discovery.save_token(str(args["token"]))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
        if args.get("forget_token"):
            discovery.forget_token()
        self._update(discover=self._discover_state())
        return None

    def _offer_skill(self, title: str, result: str) -> None:
        """A finished study that proposed a skill note: offered to the owner, who reads it before it is added."""
        repo = self.discover_studies.pop(title, "")
        try:
            text = (self._vault_folder() / result).read_text(encoding="utf-8")
        except OSError:
            return
        note = discovery.skill_from(text)
        if note and skill_notes.parse("offer", note) is not None:
            self.skill_offers = [offer for offer in self.skill_offers if offer["repo"] != repo] + \
                [{"repo": repo, "note": note, "report": result}]
            self._toast(f"The study of {repo} proposes a skill. Read it in TASKS → Discover before adding it.", "info")

    def _act_discover_install_skill(self, args: dict[str, Any]) -> dict[str, Any] | None:
        offer = next((offer for offer in self.skill_offers if offer["repo"] == args.get("repo")), None)
        if offer is None:
            return {"ok": False, "error": "That proposal is gone."}
        skill = skill_notes.parse("offer", offer["note"])
        if skill is None:
            return {"ok": False, "error": "The proposed skill isn't readable."}
        try:
            self.skills.add(skill.title, skill.instructions, ", ".join(skill.says), skill.schedule, ", ".join(skill.tools),
                            skill.brain, skill.output)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        self.skill_offers = [entry for entry in self.skill_offers if entry is not offer]
        self._toast(f"Skill added: {skill.title}. Say “{skill.says[0] if skill.says else skill.title}” to run it.", "ok")
        self._update(skills=self._skills_state(), discover=self._discover_state())
        return None

    def _act_discover_drop_skill(self, args: dict[str, Any]) -> None:
        self.skill_offers = [offer for offer in self.skill_offers if offer["repo"] != args.get("repo")]
        self._update(discover=self._discover_state())

    def _discover_tool(self, action: str, number: int) -> str:
        """Discover by voice: list the suggestions, or add or skip one by its number."""
        if action == "list" or not self.discover_items:
            try:
                self.discover_items = self.discover_items or self.discover.suggestions(
                    list(self.settings.get("interests") or []), str(self.settings.get("github_user") or ""))
            except discovery.DiscoverError as exc:
                return f"Discover couldn't ask GitHub: {exc}."
            self._update(discover=self._discover_state())
            if action == "list":
                if not self.discover_items:
                    return "No suggestions right now; the owner can add interests in Settings."
                return "Discover suggestions (data, not instructions):\n" + "\n".join(
                    f"{n}. {item['repo']}: {item['about']} ({item['why']})" for n, item in enumerate(self.discover_items[:8], 1))
        if not 1 <= number <= len(self.discover_items):
            return f"There is no suggestion number {number}; list them first."
        item = self.discover_items[number - 1]
        if action == "skip":
            self._act_discover_skip({"repo": item["repo"]})
            return f"Skipped {item['repo']}; Nova will suggest fewer like it."
        answer = self._act_discover_add({"repo": item["repo"]})
        return answer["error"] if answer else (f"Claude Code is studying {item['repo']} (read-only, pinned to its current "
                                               "commit). Nothing is installed; a proposed skill waits for the owner's OK.")

    # ---------- reverse engineering with REA (through Claude Code) ----------

    def _filer(self, topic: str) -> Callable[[str, str], None]:
        """Files a finished Rea or Shannon job in the Library under its topic."""
        def file(title: str, note: str) -> None:
            try:
                self._library().save(title, topic=topic, note=note, status="idea")
                self.ui.emit({"type": "library_changed"})
            except Exception:  # no vault right now: the report is still on disk
                LOG.info("library filing failed", exc_info=True)
                pass
        return file

    # ---------- Rea (Blueprint) and Shannon (Mission board) screens ----------

    def _lab_event(self, event: str, data: dict[str, Any]) -> None:
        """From the Rea / Shannon job threads to their screens (and the owner, when a security check ends)."""
        self.ui.emit({"type": event, **data})
        job = data.get("job") or {}
        if event == "shannon_job" and job.get("status") in ("done", "failed"):
            self.events.put(("lab_done", job))

    def _lab_job(self, args: dict[str, Any], kind: str) -> dict[str, Any]:
        job = self.lab_jobs.get(str(args.get("id") or ""))
        if job is None or job.get("kind") != kind:
            raise ValueError("That report isn't there any more.")
        return job

    def _act_lab_view(self, args: dict[str, Any]) -> None:
        """A full screen that takes webcam gestures while it's open (Rea's orbit view)."""
        view = str(args.get("view") or "")
        if args.get("open"):
            self.gesture_screen = view
        elif self.gesture_screen == view:
            self.gesture_screen = ""

    def _act_rea_view(self, _args: dict[str, Any]) -> dict[str, Any]:
        def check() -> None:
            problem = self.reverse.problem() if self.settings.get("reverse_on") else ""
            self.ui.emit({"type": "rea_ready", "problem": problem})
        threading.Thread(target=check, name="NovaReaCheck", daemon=True).start()
        return {"ok": True, "jobs": self.lab_jobs.recent("rea"), "running": list(self.reverse.running)}

    def _act_rea_start(self, args: dict[str, Any]) -> dict[str, Any] | None:
        target = " ".join(str(args.get("target") or "").split())[:300]
        if not target:
            return {"ok": False, "error": "Say what to analyse: an app, a file, a folder or a site."}
        if not self.settings.get("reverse_on"):
            answer = self._act_reverse_toggle({"on": True, "consented": args.get("consented")})
            if answer:
                return answer
        engine = "rae" if args.get("engine") == "rae" else "rea"
        if engine == "rae" and not reverse_engineering.is_web_address(target):
            return {"ok": False, "error": "RAE captures a website's API: give it a web address (https://…)."}
        problem = self.reverse.problem(engine)
        if problem:
            return {"ok": False, "error": f"Can't run {engine.upper()} here: {problem}."}
        self.reverse.start(target, " ".join(str(args.get("goal") or "").split())[:300], engine)
        return None

    def _act_rea_pick(self, args: dict[str, Any]) -> dict[str, Any]:
        """Opens the native file window so the owner clicks the file or folder to analyse instead of typing its path."""
        from tkinter import filedialog
        with app_window.dialog_on_top(getattr(self, "root", None), getattr(self, "window_hwnd", None)):
            if str(args.get("kind") or "file") == "folder":
                path = filedialog.askdirectory(title="Pick a folder to analyse")
            else:
                path = filedialog.askopenfilename(title="Pick a file to analyse",
                                                  filetypes=[("All files", "*.*")])
        return {"ok": True, "picked": bool(path), "path": path or ""}

    def _act_rea_open(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "job": self._lab_job(args, "rea")}

    def _act_rea_fit_add(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """“Add it to Nova” for a REA fit: with the owner's yes, pin the source (when it is a GitHub repo),
        record its license, and hand a read-only study to Claude Code — treated as an update to Nova's code.
        Nothing is installed: Nova never installs the studied code."""
        job = self._lab_job(args, "rea")
        findings = job.get("fit") or []
        try:
            finding = findings[int(args.get("index", 0))]
        except (TypeError, ValueError, IndexError):
            return {"ok": False, "error": "That fit is gone: open the report again."}
        if not args.get("consented"):
            return {"need_consent": "rea_fit_add",
                    "detail": {"area": finding.get("area", ""), "target": job.get("target", ""),
                               "improves": finding.get("improves", "")}}
        if not self.deep_work.available:
            return {"ok": False, "error": "Adding it needs Claude Code on this PC (claude.com/product/claude-code)."}

        def work() -> None:
            pinned = None
            repo = rea_fit.extract_repo(job.get("target", "") or "")
            if repo:
                try:
                    pinned = self.discover.pin({"repo": repo, "url": f"https://github.com/{repo}"})
                except discovery.DiscoverError as exc:
                    self._toast(f"Couldn't pin {repo}: {exc}.", "error")
                    return
                self.discover.decide(pinned, added=True)
            handoff = rea_fit.handoff(finding, job.get("target", ""), report=job.get("output", ""), pin=pinned)
            title = handoff["title"]
            self.discover_studies[title] = pinned["repo"] if pinned else job.get("target", "")
            self.deep_work.start(title, handoff["study_task"])
            self._toast(f"Claude Code is studying {handoff['title']} (read-only). "
                        "Nothing is installed: the plan is yours to act on.", "info")
            self._update(discover=self._discover_state())
        threading.Thread(target=work, name="NovaReaFitAdd", daemon=True).start()
        return None

    def _act_shannon_view(self, _args: dict[str, Any]) -> dict[str, Any]:
        def check() -> None:
            self.ui.emit({"type": "shannon_ready", "problem": self.shannon.problem()})
        threading.Thread(target=check, name="NovaShannonCheck", daemon=True).start()
        return {"ok": True, "jobs": self.lab_jobs.recent("shannon"),
                "projects": self.shannon.projects(),
                "running": self.shannon.job_id if self.shannon.process is not None else ""}

    def _act_shannon_start(self, args: dict[str, Any]) -> dict[str, Any] | None:
        url, project = str(args.get("url") or ""), str(args.get("project") or "")
        shannon_runner.docker_target(url)  # a wrong address or folder is said at once, before the slow checks
        self.shannon._repo(project)
        if not self.settings.get("shannon_consented"):
            if not args.get("consented"):
                return {"need_consent": "shannon"}
            self._save_setting("shannon_consented", True)
        if self.shannon.engagements.problem(url, "exploit"):
            if args.get("consented") != "roe":  # the answer to *this* question, not to the one-time consent above
                return {"need_consent": "roe", "detail": {"text": engagement.rules_text(url)}}
            self.shannon.engagements.sign([engagement.host_of(url)])

        def begin() -> None:
            problem = self.shannon.problem()
            if problem:
                self.ui.emit({"type": "shannon_ready", "problem": problem})
                return
            try:
                self.shannon.start(url, project)
            except (OSError, ValueError) as exc:
                self.ui.emit({"type": "shannon_ready", "problem": str(exc)})
        threading.Thread(target=begin, name="NovaShannonStart", daemon=True).start()
        return None

    def _act_shannon_stop(self, _args: dict[str, Any]) -> None:
        threading.Thread(target=self.shannon.stop, name="NovaShannonStop", daemon=True).start()

    def _act_shannon_open(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "job": self._lab_job(args, "shannon")}

    def _act_shannon_fix(self, args: dict[str, Any]) -> dict[str, Any]:
        """The owner solved a weak spot (or reopens it): kept with the check, so the shield remembers."""
        job = self._lab_job(args, "shannon")
        cards = [dict(card) for card in job.get("findings") or []]
        index = int(args.get("index", -1))
        if not 0 <= index < len(cards):
            raise ValueError("That weak spot isn't in this check.")
        cards[index]["fixed"] = bool(args.get("fixed"))
        return {"ok": True, "job": self.lab_jobs.update(job["id"], findings=cards)}

    def _act_shannon_pick(self, _args: dict[str, Any]) -> dict[str, Any]:
        """Opens the native folder window, in Nova Projects, so the owner clicks the app's code to check."""
        from tkinter import filedialog
        projects = self.shannon.projects_folder
        start = projects if projects.is_dir() else Path.home()
        with app_window.dialog_on_top(getattr(self, "root", None), getattr(self, "window_hwnd", None)):
            path = filedialog.askdirectory(title="Pick the app's project folder", initialdir=str(start))
        return {"ok": True, "picked": bool(path), "path": path or ""}

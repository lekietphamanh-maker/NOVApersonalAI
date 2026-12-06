"""Paste a build video → Nova reads it, drops a 3D model and an anatomy note on the Workplace, then offers a project.

Two tools the brain drives conversationally (build_video.py does the work):
- analyze_build_video(url): fetch the video (yt-dlp), read it with the vision brain, put the model + anatomy on the
  board, and come back with the summary and the questions to ask so the project can be scoped.
- start_build_project(...): once the owner has answered, save it as a Library project (with their OK).

Vision is local first (nothing leaves the PC); Claude or an API brain that sees pictures only when a key is set and
the privacy setting allows the owner's things online. Only the pasted link and, if Claude/an API brain is used, the
video's thumbnail leave the PC — nothing about the owner.
"""
from __future__ import annotations

import base64
import json
import re
import tempfile
from typing import Any, Callable

import api_brains
import build_video
import claude_expert


class BuildVideoActions:
    def _build_vision(self) -> tuple[Callable[[str, list[str]], str], str] | None:
        """Who reads the video's thumbnail and text: the vision model on this PC first (nothing leaves it); then
        Claude or an API brain that sees pictures, if a key is set and the privacy setting allows it online."""
        vision_model = self.state["model"].get("vision")
        if vision_model:
            base_url = self.agent.base_url
            return (lambda prompt, frames: _ask_ollama_vision(base_url, vision_model, prompt, frames),
                    "the vision model on this PC")
        if self._private_topics() == "personal":
            return None
        if claude_expert.available():
            return (lambda prompt, frames: claude_expert.ask_vision(prompt, frames, build_video.SYSTEM),
                    "Claude (online: the video's thumbnail was sent to it)")
        entry = next((item for item in [self._api_entry(), *self._api_entries()]
                      if item is not None and item.provider in api_brains.SEES_PICTURES and self._api_key(item)), None)
        if entry is None:
            return None
        key = self._api_key(entry)
        return (lambda prompt, frames: api_brains.look_at_picture(entry, key, base64.b64decode(frames[0]), prompt) if frames
                else "no frame", f"{entry.label} (online: the video's thumbnail was sent to it)")

    def _build_video_tool(self, name: str, arguments: dict[str, Any],
                          approve: Callable[[str, dict[str, Any]], str]) -> str:
        if name == "analyze_build_video":
            return self._analyze_build_video(str(arguments.get("url") or ""))
        return self._start_build_project(arguments, approve)

    def _analyze_build_video(self, pasted: str) -> str:
        url = build_video.is_video_link(pasted) or (pasted.strip() if re.match(r"https?://\S+$", pasted.strip()) else None)
        if not url:
            return "Not done: give the video link the owner shared (a YouTube, Instagram, TikTok... address)."
        vision = self._build_vision()
        if vision is None:
            return ("Nova can't read videos yet: set up the vision model (SETTINGS → Downloads → Set up everything), "
                    "or add an API brain or Claude key that sees pictures.")
        ask, who = vision
        with tempfile.TemporaryDirectory() as workdir:
            try:
                media = build_video.fetch_media(url, workdir)
            except build_video.VideoFetchError as exc:
                return f"Not done: {exc}"
            try:
                analysis = build_video.analyse(media, ask)
            except Exception as exc:  # noqa: BLE001 - the vision brain or a timeout: say so, don't crash the turn
                return f"Not done: reading the video failed ({str(exc)[:200]})."
        self._last_build = analysis
        if not analysis.is_build:
            return (f"That video doesn't look like a build — I couldn't pick out parts to model (read by {who}). "
                    "Tell the owner, and ask if they still want to start a project around it anyway.")
        self.ui.emit({"type": "workplace_command", "command": "add_build", "title": analysis.title,
                      "spec": json.dumps(build_video.model_spec(analysis)), "anatomy": build_video.anatomy_text(analysis)})
        questions = " ".join(f"({index + 1}) {question['q']}" for index, question in enumerate(build_video.SCOPING_QUESTIONS))
        return (f"Put a 3D model of {analysis.title} and its anatomy on the Workplace (read by {who}). {analysis.summary} "
                "Now, out loud, ask the owner if they want to start a project for this, then ask these one at a time to "
                f"scope it: {questions} When they've answered, call start_build_project with the title and their answers.")

    def _start_build_project(self, arguments: dict[str, Any],
                             approve: Callable[[str, dict[str, Any]], str]) -> str:
        title = " ".join(str(arguments.get("title") or "").split())[:80]
        analysis = self._last_build
        if analysis is None or (title and title.lower() not in analysis.title.lower()
                                and analysis.title.lower() not in title.lower()):
            if not title:
                return "Not done: analyze the build video first (analyze_build_video), or give the project a title."
            analysis = build_video.BuildAnalysis(url="", title=title, summary="", is_build=False)
        answers = {key: str(arguments.get(key) or "") for key in ("purpose", "budget", "approach", "skill", "timeline")}
        fields = build_video.project_fields(analysis, answers)
        if not approve("start_build_project", {"summary": "Save this to your library as a project to build:\n\n"
                                               f"{fields['title']} (idea)\nNext step: {fields['next']}"}):
            return "The owner declined; nothing was saved."
        try:
            shelf = self._library()
            project = shelf.save(fields["title"], new=True, status="idea", next=fields["next"], note=fields["note"])
        except (ValueError, OSError) as exc:
            return f"Not saved: {exc}"
        self.ui.emit({"type": "library_changed"})
        return f"Saved “{project.title}” as an idea to build in the library. The video's model and anatomy stay on the Workplace."


def _ask_ollama_vision(base_url: str, model: str, prompt: str, frames_b64: list[str]) -> str:
    """The vision model on this PC reads the thumbnails and the prompt; raw reply (build_video parses it defensively)."""
    from agent import _http_json
    response = _http_json(f"{base_url}/api/chat", {
        "model": model, "stream": False, "keep_alive": "10m",
        "messages": [{"role": "user", "content": prompt, "images": [frame for frame in frames_b64[:4] if frame]}],
        "options": {"temperature": 0.2, "num_predict": 900}}, timeout=300)
    return str(response.get("message", {}).get("content", ""))

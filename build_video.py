"""Paste a link to a build video (YouTube, Instagram, TikTok, Vimeo...) and Nova works out what is being built: a
short write-up, the parts (an anatomy), and a rough 3D model she drops on the Workplace board. Then she offers to
start a project and asks the few things she needs to scope it.

How it works, in testable pieces:
- `is_video_link` spots a video URL in whatever was pasted.
- `fetch_media` pulls the title, description and a thumbnail with yt-dlp (no full download, no ffmpeg). The runner
  is injected so it can be tested without the network.
- `analyse` asks the vision brain (Claude when a key is set, else the local model) to read the thumbnail and text
  and return, as JSON, the build and its parts laid out in 3D. `parse_analysis` turns that into a `BuildAnalysis`.
- `model_spec` is the 3D model for the board (primitives the viewer draws); `anatomy_text` is the parts write-up.
- `SCOPING_QUESTIONS` and `project_fields` turn the owner's answers into a Library project.

Only the pasted link leaves the PC (to the video host and, if used, to Claude). Nothing about the owner is sent.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

# Hosts whose links are worth analysing as a build video. Matched on the host, so sub-domains (m.youtube.com) count.
VIDEO_HOSTS = ("youtube.com", "youtu.be", "instagram.com", "tiktok.com", "vimeo.com", "facebook.com", "fb.watch",
               "dailymotion.com", "bilibili.com", "twitch.tv", "reddit.com", "x.com", "twitter.com")
_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)

# The primitives the board's 3D viewer can draw. Anything else the model returns is snapped to "box".
SHAPES = ("box", "cylinder", "sphere", "cone", "tube", "plate", "wheel", "rod")
MAX_PARTS = 24
_FRAMES = 4  # thumbnails/stills handed to the vision brain


@dataclass
class Part:
    name: str
    shape: str = "box"
    qty: int = 1
    material: str = ""
    function: str = ""
    size: tuple[float, float, float] = (1.0, 1.0, 1.0)
    pos: tuple[float, float, float] = (0.0, 0.0, 0.0)
    color: str = "#8fe9d0"


@dataclass
class BuildAnalysis:
    url: str
    title: str
    summary: str
    parts: list[Part] = field(default_factory=list)
    tools_needed: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    is_build: bool = True


class VideoFetchError(RuntimeError):
    """The link couldn't be fetched (yt-dlp missing, private post, host down). Carries a message for the owner."""


def is_video_link(text: str) -> str | None:
    """The first video URL in the pasted text, or None. Host-based, so query strings and share params are fine."""
    for match in _URL.findall(text or ""):
        url = match.rstrip(").,]}>\"'")
        host = re.sub(r"^www\.|^m\.", "", (re.split(r"/+", url, maxsplit=2)[1] if "://" in url else "").lower())
        if any(host == known or host.endswith("." + known) for known in VIDEO_HOSTS):
            return url
    return None


# ---- fetch (metadata + a thumbnail) ----

@dataclass
class VideoMedia:
    url: str
    title: str
    description: str
    uploader: str
    duration: float
    tags: list[str]
    frames_b64: list[str]  # JPEG thumbnails, base64, for the vision brain


def _run_ytdlp(args: list[str], timeout: int) -> tuple[int, str, str]:
    import subprocess
    proc = subprocess.run(["yt-dlp", *args], capture_output=True, text=True, timeout=timeout)  # noqa: S603,S607
    return proc.returncode, proc.stdout, proc.stderr


def fetch_media(url: str, workdir: str | Path, run: Callable[[list[str], int], tuple[int, str, str]] = _run_ytdlp,
                timeout: int = 120) -> VideoMedia:
    """Title, description and a thumbnail for the video, via yt-dlp (no full download). `run` is injected for tests.
    Raises VideoFetchError with a plain message on any failure."""
    import base64
    folder = Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    template = str(folder / "clip.%(ext)s")
    try:
        code, _out, err = run(["--skip-download", "--write-info-json", "--write-thumbnail",
                               "--convert-thumbnails", "jpg", "--no-playlist", "-o", template, url], timeout)
    except FileNotFoundError:
        raise VideoFetchError("yt-dlp isn't installed, so Nova can't open video links yet. Add it in Settings → Need to.")
    except Exception as exc:  # noqa: BLE001 - timeouts, OS errors: one message for the owner
        raise VideoFetchError(f"Couldn't reach that video: {exc}")
    info_files = list(folder.glob("*.info.json"))
    if code != 0 or not info_files:
        hint = "the post may be private or need a sign-in" if "instagram" in url or "login" in (err or "").lower() \
            else "the link may be wrong or the host is blocking downloads"
        raise VideoFetchError(f"Couldn't read that video — {hint}.")
    meta = json.loads(info_files[0].read_text(encoding="utf-8"))
    frames = []
    for image in sorted(folder.glob("*.jpg"))[:_FRAMES]:
        try:
            frames.append(base64.b64encode(image.read_bytes()).decode())
        except OSError:
            continue
    return VideoMedia(
        url=str(meta.get("webpage_url") or url),
        title=str(meta.get("title") or "").strip(),
        description=str(meta.get("description") or "").strip()[:4000],
        uploader=str(meta.get("uploader") or meta.get("channel") or "").strip(),
        duration=float(meta.get("duration") or 0),
        tags=[str(tag) for tag in (meta.get("tags") or [])][:20],
        frames_b64=frames,
    )


# ---- analysis (vision brain, JSON-constrained) ----

SYSTEM = ("You are Nova's build analyst. From a build/DIY/mechanical video's thumbnail and text, work out what is "
          "being built and the parts it is made of, and lay those parts out as a rough 3D model. Reply with ONLY a "
          "JSON object, no prose, no code fence.")


def build_prompt(media: VideoMedia) -> str:
    shapes = ", ".join(SHAPES)
    return (
        f"Video title: {media.title}\nChannel: {media.uploader}\nTags: {', '.join(media.tags)}\n"
        f"Description:\n{media.description[:1500]}\n\n"
        "Return JSON with this shape:\n"
        '{"is_build": true/false (is this actually something being built/made?),\n'
        ' "title": short name of the thing being built,\n'
        ' "summary": 2-3 sentences on what it is and how it goes together,\n'
        ' "parts": [ {"name","qty" (int),"material","function",\n'
        f'   "shape": one of [{shapes}],\n'
        '    "size": [x,y,z] rough proportions 0.1-10, "pos": [x,y,z] where it sits, centre at 0,\n'
        '    "color": "#rrggbb"} ],  // up to 24 main parts, placed so together they look like the thing\n'
        ' "tools_needed": [..], "skills": [..] }\n'
        "Make the part positions actually resemble the object. If it is not a build, set is_build false and leave "
        "parts empty.")


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _triple(value: Any, default: tuple[float, float, float]) -> tuple[float, float, float]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return (_num(value[0], default[0]), _num(value[1], default[1]), _num(value[2], default[2]))
    return default


def _color(value: Any) -> str:
    text = str(value or "").strip()
    return text if re.fullmatch(r"#[0-9a-fA-F]{6}", text) else "#8fe9d0"


def _parts(raw: Any) -> list[Part]:
    parts: list[Part] = []
    for item in (raw if isinstance(raw, list) else [])[:MAX_PARTS]:
        if not isinstance(item, dict):
            continue
        name = " ".join(str(item.get("name") or "").split())[:60]
        if not name:
            continue
        shape = str(item.get("shape") or "box").lower()
        size = _triple(item.get("size"), (1.0, 1.0, 1.0))
        parts.append(Part(
            name=name, shape=shape if shape in SHAPES else "box",
            qty=max(1, int(_num(item.get("qty"), 1))), material=str(item.get("material") or "")[:40],
            function=" ".join(str(item.get("function") or "").split())[:160],
            size=tuple(min(10.0, max(0.1, value)) for value in size),  # type: ignore[arg-type]
            pos=_triple(item.get("pos"), (0.0, 0.0, 0.0)), color=_color(item.get("color")),
        ))
    return parts


def parse_analysis(raw: str, url: str) -> BuildAnalysis:
    """The vision brain's reply (expected JSON, maybe wrapped in prose) -> a BuildAnalysis. Defensive: a reply that
    isn't usable JSON becomes a not-a-build result rather than an error."""
    match = re.search(r"\{.*\}", raw or "", re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    parts = _parts(data.get("parts"))
    return BuildAnalysis(
        url=url,
        title=" ".join(str(data.get("title") or "").split())[:80] or "this build",
        summary=str(data.get("summary") or "").strip()[:800],
        parts=parts,
        tools_needed=[str(tool)[:40] for tool in (data.get("tools_needed") or []) if str(tool).strip()][:12],
        skills=[str(skill)[:40] for skill in (data.get("skills") or []) if str(skill).strip()][:12],
        is_build=bool(data.get("is_build", True)) and bool(parts),
    )


def analyse(media: VideoMedia, ask: Callable[[str, list[str]], str]) -> BuildAnalysis:
    """`ask(prompt, frames_b64) -> raw reply`. The caller supplies Claude's or the local model's vision call."""
    return parse_analysis(ask(build_prompt(media), media.frames_b64), media.url)


# ---- what Nova puts on the board and says ----

def model_spec(analysis: BuildAnalysis) -> dict[str, Any]:
    """The 3D model for a Workplace 'model' item: primitives the board viewer draws."""
    return {"version": 1, "title": analysis.title, "parts": [
        {"name": part.name, "shape": part.shape, "size": list(part.size), "pos": list(part.pos),
         "color": part.color, "qty": part.qty} for part in analysis.parts]}


def anatomy_text(analysis: BuildAnalysis) -> str:
    """The parts breakdown, as a Workplace note (one part per line)."""
    lines = [f"{analysis.title} — parts"]
    for part in analysis.parts:
        count = f"{part.qty}× " if part.qty > 1 else ""
        extra = " · ".join(bit for bit in (part.material, part.function) if bit)
        lines.append(f"- {count}{part.name}" + (f" ({extra})" if extra else ""))
    if analysis.tools_needed:
        lines.append("Tools: " + ", ".join(analysis.tools_needed))
    return "\n".join(lines)


SCOPING_QUESTIONS = [
    {"key": "purpose", "q": "What do you want this build to do — what's it for?"},
    {"key": "budget", "q": "What's your budget for it?"},
    {"key": "approach", "q": "How do you want to build it — buy a kit, source the parts yourself, or improvise with what you've got?"},
    {"key": "skill", "q": "How much have you built before — first time, some, or a lot?"},
    {"key": "timeline", "q": "Any deadline, or is it open-ended?"},
]


def project_fields(analysis: BuildAnalysis, answers: dict[str, str]) -> dict[str, str]:
    """Turn the analysis and the owner's answers into Library.save arguments (title, status, next, note)."""
    answers = {key: " ".join(str(answers.get(key, "")).split()) for key, _ in [(q["key"], q) for q in SCOPING_QUESTIONS]}
    note_lines = [analysis.summary.strip(), "", "Source: " + analysis.url, "", anatomy_text(analysis), ""]
    for question in SCOPING_QUESTIONS:
        reply = answers.get(question["key"])
        if reply:
            note_lines.append(f"- {question['q']} {reply}")
    first_step = answers.get("approach") or (f"Get the parts: {', '.join(part.name for part in analysis.parts[:4])}"
                                             if analysis.parts else "Plan the build")
    return {"title": analysis.title, "status": "idea", "next": first_step, "note": "\n".join(note_lines).strip()}

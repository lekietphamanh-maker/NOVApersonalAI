"""Edge0 (github.com/Edge0-AI/Edge0) as the model on this PC: its edge0-infer server runs the 35B MoE in about 3.5 GB
of RAM by streaming experts from disk. It speaks the OpenAI chat format on 127.0.0.1; Nova's local loop speaks Ollama's,
so this turns one into the other. It answers one request at a time: a second one waits here briefly, and when the
server is still busy (or down) the turn falls back to Ollama, so nothing fails because Edge0 is in use.
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_PORT = 8000
DEVICES = ("cpu", "vulkan")
LABEL = "Edge0 35B"
WAIT_FOR_TURN = 20.0     # seconds a request waits for another one on this PC to finish before Ollama answers instead
READY_TIMEOUT = 600.0    # the 35B loads and warms up before the server listens
REPLY_TIMEOUT = 300


class Edge0Busy(Exception):
    """Edge0 can't take this request now (busy, not running, or it failed): the caller falls back to Ollama."""


@dataclass
class Settings:
    on: bool = False
    exe: str = ""        # edge0-infer.exe (build\\windows\\bin or build\\windows-vulkan\\bin)
    model_dir: str = ""  # the converted asset folder, the one with model.json
    device: str = "cpu"
    port: int = DEFAULT_PORT

    @staticmethod
    def from_saved(saved: Any) -> "Settings":
        saved = saved if isinstance(saved, dict) else {}
        port = saved.get("port")
        return Settings(on=saved.get("on") is True, exe=str(saved.get("exe") or "").strip(),
                        model_dir=str(saved.get("model_dir") or "").strip(),
                        device=saved.get("device") if saved.get("device") in DEVICES else "cpu",
                        port=port if isinstance(port, int) and 1024 <= port <= 65535 else DEFAULT_PORT)

    def as_dict(self) -> dict[str, Any]:
        return {"on": self.on, "exe": self.exe, "model_dir": self.model_dir, "device": self.device, "port": self.port}

    def problem(self) -> str:
        """Why Nova can't start Edge0 itself ("" when it can). Without a path, Nova uses a server already running."""
        if self.exe and not Path(self.exe).is_file():
            return f"edge0-infer isn't at {self.exe}"
        if self.exe and not (Path(self.model_dir) / "model.json").is_file():
            return "the model folder must be the converted one, with model.json in it"
        return ""


# ---------- Ollama's chat format to the OpenAI one, and back ----------

def openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ollama tool calls carry no ids; tool results follow their calls in order, so each gets the id of its call."""
    out: list[dict[str, Any]] = []
    waiting: list[str] = []
    for number, message in enumerate(messages):
        role = message.get("role")
        if role == "assistant":
            calls = [call for call in message.get("tool_calls") or [] if isinstance(call, dict)]
            ids = [str(call.get("id") or f"call_{number}_{index}") for index, call in enumerate(calls)]
            entry: dict[str, Any] = {"role": "assistant", "content": message.get("content") or ""}
            if calls:
                entry["tool_calls"] = [{"id": ident, "type": "function", "function": {
                    "name": (call.get("function") or {}).get("name", ""),
                    "arguments": _arguments_text((call.get("function") or {}).get("arguments"))}}
                    for ident, call in zip(ids, calls)]
            waiting = ids
            out.append(entry)
        elif role == "tool":
            ident = waiting.pop(0) if waiting else f"call_{number}"
            out.append({"role": "tool", "tool_call_id": ident, "content": str(message.get("content") or "")})
        elif role in ("system", "user"):
            out.append({"role": role, "content": str(message.get("content") or "")})
    return out


def _arguments_text(arguments: Any) -> str:
    return arguments if isinstance(arguments, str) else json.dumps(arguments or {}, ensure_ascii=False)


def _arguments_dict(text: str) -> Any:
    try:
        return json.loads(text or "{}")
    except ValueError:
        return text  # Nova's loop answers INVALID_JSON and the model tries again


def request_body(alias: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], think: bool,
                 stream: bool) -> dict[str, Any]:
    """Only fields edge0-infer accepts: it refuses unknown ones with 400."""
    body: dict[str, Any] = {"model": alias, "messages": openai_messages(messages), "stream": stream,
                            "reasoning_effort": "medium" if think else "none",
                            "max_tokens": 2560 if think else 1024, "temperature": 0.6 if think else 0.25}
    if think:
        body.update(top_p=0.95, top_k=20)
    if tools:
        body["tools"] = tools  # Nova's local tools are already OpenAI function tools
    return body


def ollama_reply(content: str, calls: dict[int, dict[str, str]]) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = [{"id": calls[index]["id"], "function": {
            "name": calls[index]["name"], "arguments": _arguments_dict(calls[index]["arguments"])}} for index in sorted(calls)]
    return {"message": message}


@dataclass
class Edge0:
    settings: Settings
    opener: Callable[..., Any] = field(default=urlopen, repr=False)
    alias: str = ""
    process: subprocess.Popen | None = field(default=None, repr=False)
    _turn: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.settings.port}/v1"

    def _get(self, path: str, timeout: float) -> Any:
        with self.opener(Request(self.base_url + path, headers={"Accept": "application/json"}), timeout=timeout) as response:
            return json.loads(response.read())

    def ready(self, timeout: float = 2.0) -> bool:
        """Up and serving a model: remembers its alias, which every request must name."""
        try:
            data = self._get("/models", timeout)
        except (HTTPError, URLError, OSError, ValueError):
            return False
        ids = [str(item.get("id")) for item in (data.get("data") or []) if isinstance(item, dict) and item.get("id")]
        if ids:
            self.alias = ids[0]
        return bool(ids)

    def start(self, popen: Callable[..., Any] = subprocess.Popen, sleep: Callable[[float], None] = time.sleep,
              clock: Callable[[], float] = time.monotonic) -> None:
        """Start edge0-infer serve when a path is set and nothing answers yet. Bound to 127.0.0.1 only (its default)."""
        if self.ready() or not self.settings.exe:
            return
        problem = self.settings.problem()
        if problem:
            raise Edge0Busy(problem)
        exe = Path(self.settings.exe)
        self.process = popen([str(exe), "serve", "--model", self.settings.model_dir, "--device", self.settings.device,
                              "--port", str(self.settings.port)], cwd=str(exe.parent), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        deadline = clock() + READY_TIMEOUT
        while clock() < deadline:
            if self.process.poll() is not None:
                raise Edge0Busy("edge0-infer stopped while loading the model (check the model folder and the device)")
            if self.ready():
                return
            sleep(1.0)
        self.stop()
        raise Edge0Busy("edge0-infer didn't finish loading the model in 10 minutes")

    def stop(self) -> None:
        if self.process is None or self.process.poll() is not None:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], think: bool,
             on_text: Callable[[str], None] | None) -> dict[str, Any]:
        """One model call in Ollama's reply shape. Raises Edge0Busy when Ollama should answer instead."""
        if not self._turn.acquire(timeout=WAIT_FOR_TURN):
            raise Edge0Busy("Edge0 is answering another request")
        try:
            if not self.alias and not self.ready():
                raise Edge0Busy(f"Edge0 isn't running at {self.base_url}")
            body = request_body(self.alias, messages, tools, think, on_text is not None)
            request = Request(self.base_url + "/chat/completions", data=json.dumps(body, ensure_ascii=False).encode(),
                              headers={"Content-Type": "application/json", "Authorization": "Bearer nova"})
            try:
                with self.opener(request, timeout=REPLY_TIMEOUT) as response:
                    return _read_stream(response, on_text) if on_text is not None else _read_whole(response)
            except HTTPError as exc:
                if exc.code == 404:
                    self.alias = ""  # restarted with another model: ask its name again next time
                raise Edge0Busy(f"Edge0 answered {exc.code}" + (" (busy)" if exc.code == 429 else "")) from exc
            except (URLError, OSError, ValueError) as exc:
                self.alias = ""
                raise Edge0Busy(f"Edge0 stopped answering ({exc})") from exc
        finally:
            self._turn.release()


def _read_whole(response: Any) -> dict[str, Any]:
    choice = (json.loads(response.read()).get("choices") or [{}])[0]
    message = choice.get("message") or {}
    calls = {index: {"id": str(call.get("id") or f"call_{index}"), "name": (call.get("function") or {}).get("name", ""),
                     "arguments": _arguments_text((call.get("function") or {}).get("arguments"))}
             for index, call in enumerate(message.get("tool_calls") or [])}
    return ollama_reply(message.get("content") or "", calls)


def _read_stream(response: Any, on_text: Callable[[str], None]) -> dict[str, Any]:
    text: list[str] = []
    calls: dict[int, dict[str, str]] = {}
    for raw in response:
        line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else str(raw).strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            chunk = json.loads(data)
        except ValueError:
            continue
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            if delta.get("content"):  # reasoning_content is never spoken, like Ollama's thinking
                text.append(delta["content"])
                on_text(delta["content"])
            for call in delta.get("tool_calls") or []:
                slot = calls.setdefault(int(call.get("index", len(calls))), {"id": "", "name": "", "arguments": ""})
                slot["id"] = call.get("id") or slot["id"] or f"call_{len(calls) - 1}"
                function = call.get("function") or {}
                slot["name"] += function.get("name") or ""
                slot["arguments"] += function.get("arguments") or ""
    return ollama_reply("".join(text), calls)

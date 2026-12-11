"""Nova's one page reader: every collector fetches through it, and a page Nova reads becomes clean Markdown.

- `Fetcher` / `fetch`: one HTTP client for the news desk, the brief and the daily watch. Timeouts, retries with
  back-off for passing failures (timeouts, 429, 5xx), polite pacing per host, GitHub's search limit waited out, and API
  keys kept out of every message and log.
- `main_content`: a page without its menus, ads and footers, as Markdown. Defuddle (MIT, by Steph Ango) does it when
  the owner installed it in Settings (it runs through Node); otherwise the Python reader below does.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

import node_runtime
from data_folder import data_dir

try:
    import httpx2 as httpx  # HTTPX's current line (the Anthropic SDK already ships it)
except ImportError:  # pragma: no cover - plain httpx works the same
    import httpx

USER_AGENT = "Nova/1.0 (personal assistant)"
RETRY_STATUS = {429, 500, 502, 503, 504}
RATE_LIMIT_WAIT_LIMIT = 65  # GitHub's unauthenticated search allows 10 a minute: one wait, never a long stall
MAX_BODY_BYTES = 2_000_000
_SECRETS = re.compile(r"(apikey|api_key|token|key)=[^&\s]+", re.IGNORECASE)


def redact(text: str) -> str:
    return _SECRETS.sub(r"\1=***", str(text))


class FetchError(OSError):
    """A source that couldn't be read. An OSError, so callers that already handle network failures handle it too."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(redact(message))
        self.status = status


class Fetcher:
    def __init__(self, timeout: float = 20, retries: int = 2, client: Any = None, sleep=time.sleep) -> None:
        self.client = client or httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT})
        self.retries = retries
        self.sleep = sleep
        self._last: dict[str, float] = {}

    def pace(self, host: str, seconds: float) -> None:
        """Wait so that requests to one host are at least `seconds` apart (GDELT asks for one every 5 s)."""
        wait = self._last.get(host, 0) + seconds - time.monotonic()
        if wait > 0:
            self.sleep(wait)
        self._last[host] = time.monotonic()

    def get(self, url: str, params: dict[str, Any] | None = None, accept: str = "*/*", every: float = 0) -> Any:
        """The response, after up to `retries` more tries for passing failures. Raises FetchError otherwise."""
        host = re.sub(r"^https?://([^/]+).*$", r"\1", url)
        for attempt in range(self.retries + 1):
            if every:
                self.pace(host, every)
            wait = min(30, 2 * 2 ** attempt)  # 2 s, 4 s, …
            try:
                response = self.client.get(url, params=params, headers={"Accept": accept})
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt == self.retries:
                    raise FetchError(f"{host}: {type(exc).__name__}: {exc}") from None
            else:
                if response.status_code < 400:
                    return response
                limit_wait = _rate_limit_wait(response)
                if (response.status_code not in RETRY_STATUS and limit_wait is None) or attempt == self.retries:
                    raise FetchError(f"{host} answered HTTP {response.status_code}: {response.text[:200]}",
                                     response.status_code)
                retry_after = response.headers.get("Retry-After", "")
                if limit_wait is not None:
                    wait = limit_wait
                elif retry_after.isdigit() and int(retry_after) <= 60:
                    wait = max(wait, int(retry_after))
                elif response.status_code == 429:  # "too fast": a paced host (GDELT) gets a clearly longer break
                    wait = max(wait, 2 * every)
            self.sleep(wait)
        raise FetchError(f"{host}: no answer")  # pragma: no cover - the loop always returns or raises


def _rate_limit_wait(response: Any) -> float | None:
    """Seconds until GitHub's rate limit resets, when it answered 403/429 for that and the reset is close enough."""
    reset = response.headers.get("X-RateLimit-Reset", "")
    if response.status_code not in (403, 429) or not reset.isdigit():
        return None
    wait = int(reset) - time.time() + 1
    return wait if 0 < wait <= RATE_LIMIT_WAIT_LIMIT else None


_shared: Fetcher | None = None


def fetch(url: str, accept: str = "*/*") -> bytes:
    """A source's body (at most 2 MB) through the shared client: a passing failure is tried once more."""
    global _shared
    if _shared is None:
        _shared = Fetcher(timeout=12, retries=1)
    return _shared.get(url, accept=accept).content[:MAX_BODY_BYTES]


# ---------- Main content: Defuddle through Node, or the Python reader ----------

DEFUDDLE_PACKAGES = ("defuddle@0.19.13", "linkedom@0.18.15")
DEFUDDLE_SECONDS = 20
SCRIPT = Path(__file__).with_name("scripts") / "defuddle_page.mjs"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Node and npm never flash a console on Windows


@dataclass(frozen=True)
class Page:
    title: str
    markdown: str
    reader: str  # "Defuddle" or "Python reader"


def defuddle_folder() -> Path:
    return data_dir() / "page_reader"


def defuddle_installed(folder: Path) -> bool:
    return all((folder / "node_modules" / name.split("@")[0] / "package.json").exists() for name in DEFUDDLE_PACKAGES)


def install_defuddle(node: Path, folder: Path, run: Callable[..., Any] = subprocess.run) -> None:
    """npm installs the pinned Defuddle and linkedom into Nova's data folder; their install scripts never run."""
    folder.mkdir(parents=True, exist_ok=True)
    npm = node.with_name("npm.cmd" if sys.platform == "win32" else "npm")
    if not npm.exists():
        npm = Path(shutil.which("npm") or "npm")
    done = run([str(npm), "install", "--prefix", str(folder), "--no-audit", "--no-fund", "--ignore-scripts",
                *DEFUDDLE_PACKAGES], capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW)
    if done.returncode != 0 or not defuddle_installed(folder):
        raise RuntimeError(f"npm couldn't install Defuddle: {(done.stderr or done.stdout or '').strip()[-300:]}")


def main_content(html: str, url: str, node: Path | None = None, folder: Path | None = None,
                 run: Callable[..., Any] = subprocess.run) -> Page:
    """The page's own text as Markdown. Defuddle when the owner installed it and Node is here (found when not given);
    the Python reader otherwise, or when Defuddle fails on this page."""
    folder = folder or defuddle_folder()
    if defuddle_installed(folder):
        node = node or node_runtime.find()
    if node is not None and defuddle_installed(folder):
        try:
            done = run([str(node), str(SCRIPT), str(folder), url], input=html, capture_output=True, text=True,
                       encoding="utf-8", timeout=DEFUDDLE_SECONDS, creationflags=NO_WINDOW)
            if done.returncode == 0:
                result = json.loads(done.stdout)
                if str(result.get("markdown", "")).strip():
                    return Page(str(result.get("title") or ""), str(result["markdown"]).strip(), "Defuddle")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass  # the Python reader below still gives the page
    reader = MarkdownReader()
    reader.feed(html)
    return Page(reader.title.strip(), reader.markdown(), "Python reader")


class MarkdownReader(HTMLParser):
    """A page's readable text as Markdown: headings, paragraphs, list items and links, without scripts, styles,
    menus, headers, footers, side panels or forms. When the page marks its main part (<article> or <main>), only
    that part is kept."""

    SKIP = frozenset({"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside", "form",
                      "button", "iframe", "select"})
    BLOCK = frozenset({"p", "div", "section", "br", "tr", "blockquote", "pre", "table", "ul", "ol", "dl", "dt", "dd"})
    HEADINGS = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "h5": "##### ", "h6": "###### "}
    MAIN = frozenset({"article", "main"})

    def __init__(self, skip: frozenset[str] = SKIP) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = skip
        self.everything: list[str] = []
        self.main: list[str] = []
        self.title = ""
        self._skipping = 0
        self._in_main = 0
        self._in_title = False
        self._link: str | None = None

    def _add(self, text: str) -> None:
        self.everything.append(text)
        if self._in_main:
            self.main.append(text)

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.skip:
            self._skipping += 1
        elif tag == "title":
            self._in_title = True
        elif self._skipping:
            return
        elif tag in self.MAIN:
            self._in_main += 1
        elif tag in self.HEADINGS:
            self._add("\n\n" + self.HEADINGS[tag])
        elif tag == "li":
            self._add("\n- ")
        elif tag in self.BLOCK:
            self._add("\n\n")
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self._link = href if href.startswith(("http://", "https://")) else None
            if self._link:
                self._add("[")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.skip:
            self._skipping = max(0, self._skipping - 1)
        elif tag == "title":
            self._in_title = False
        elif self._skipping:
            return
        elif tag in self.MAIN:
            self._in_main = max(0, self._in_main - 1)
        elif tag in self.HEADINGS or tag in self.BLOCK:
            self._add("\n\n")
        elif tag == "a" and self._link:
            self._add(f"]({self._link})")
            self._link = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self._skipping and data:
            words = " ".join(data.split())  # keeps one space at either end, so words don't run into links
            self._add((" " if data[0].isspace() else "") + words + (" " if words and data[-1].isspace() else ""))

    def markdown(self) -> str:
        chosen = self.main if "".join(self.main).strip() else self.everything
        text = re.sub(r"\[\s*\]\([^)]*\)", "", "".join(chosen))  # a link with no words (an icon)
        lines = [" ".join(line.split()) for line in text.splitlines()]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

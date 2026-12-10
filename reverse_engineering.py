"""Reverse engineering with REA (github.com/morluto/rea), through Claude Code on the owner's plan.

"Reverse engineer <app, site, file or project>" starts a background job: Claude Code gets REA as its only MCP server
(the npm package pinned to one version, run with npx; Node.js 22.23+ must be installed) and works out how the target
works. The report goes to outputs/ and a Library entry under "Reverse engineering" (target, date, a summary, where the
full report is), so it can be found again and turned into something with Discover's "Add to Nova".

REA reads files and can run or drive the target with the owner's permissions; only software and services the owner is
allowed to analyse. The switch in Settings is off until they read that and turn it on.

When a job finishes, rea_fit scores the report against what Nova can do and stores any fits with the job (and as
fit.json beside the blueprint), so the Rea screen can show what would make Nova better.

The second engine, RAE (reverse-api-engineer, github.com/kalil0321/reverse-api-engineer, MIT), is for a web address:
its agent browses the site in a headless browser of its own (never the owner's Chrome), records the traffic and writes
a ready-to-run API client. Same switch, same consent, same Library and outputs; the client and the recording stay in
the job's folder.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable

import node_runtime
import rea_fit
from lab_jobs import JobLog
from claude_code import API_KEY_VARIABLES, find as find_claude
from atomic_file import atomic_write

REA_PACKAGE = "rea-agents@6.9.0"  # pinned: a new REA version is a change to Nova, reviewed like any other
NODE_NEEDED = ((22, 23, 4), (24, 22, 1), (26, 12, 1))  # REA's engines: ^22.23.4 || ^24.22.1 || >=26.12.1
ALLOWED_TOOLS = "mcp__rea,Read,Glob,Grep,WebSearch,WebFetch"
TIMEOUT_SECONDS = 45 * 60
LIBRARY_TOPIC = "Reverse engineering"
INSTRUCTIONS = ("You are reverse engineering something for Nova's owner, who is allowed to analyse it. Use the rea tools "
                "to inspect it; prefer static analysis, and only run or drive it when that is needed to answer. Don't "
                "change, patch or bypass anything (no cracking, no licence or DRM circumvention). Answer in Markdown: "
                "a three-line summary first, then how it is built (stack, structure, main parts), how the part asked "
                "about works, with the evidence for each conclusion, and what you couldn't determine.\n\n"
                "Then, last, a ```json block for Nova's blueprint of it: {\"parts\": [{\"id\": \"short-id\", "
                "\"name\": \"…\", \"kind\": \"ui|logic|data|network|storage|native|external\", \"summary\": \"one "
                "sentence\", \"findings\": [\"…\"]}], \"links\": [{\"from\": \"id\", \"to\": \"id\", \"label\": "
                "\"how they talk\"}]}, with its 3 to 12 main parts.\n\n")
BLUEPRINT = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)
MAX_PARTS = 12


def blueprint(report: str) -> tuple[str, dict]:
    """The report without its blueprint block, and the blueprint (parts and links, checked and trimmed)."""
    found = BLUEPRINT.findall(report)
    if not found:
        return report, {"parts": [], "links": []}
    try:
        data = json.loads(found[-1])
    except ValueError:
        return report, {"parts": [], "links": []}
    words = lambda value, limit: " ".join(str(value or "").split())[:limit]  # noqa: E731
    parts = [{"id": words(part.get("id"), 40) or f"part-{index}", "name": words(part.get("name"), 60),
              "kind": words(part.get("kind"), 20) or "logic", "summary": words(part.get("summary"), 300),
              "findings": [words(item, 300) for item in (part.get("findings") or [])[:8] if words(item, 300)]}
             for index, part in enumerate(data.get("parts") or []) if isinstance(part, dict) and words(part.get("name"), 60)][:MAX_PARTS]
    ids = {part["id"] for part in parts}
    links = [{"from": link["from"], "to": link["to"], "label": words(link.get("label"), 60)}
             for link in data.get("links") or [] if isinstance(link, dict) and link.get("from") in ids and link.get("to") in ids][:40]
    cleaned = report[:report.rfind("```json")].rstrip()
    return cleaned, {"parts": parts, "links": links}


def progress_line(event: dict) -> str:
    """One line for the live feed from Claude Code's stream: what tool it's using on what."""
    if event.get("type") != "assistant":
        return ""
    for block in (event.get("message") or {}).get("content") or []:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            name = str(block.get("name", "")).removeprefix("mcp__rea__")
            detail = next((str(value) for value in (block.get("input") or {}).values() if isinstance(value, str)), "")
            return f"{name}: {' '.join(detail.split())[:90]}" if detail else name
    return ""


def node_version(run: Callable[..., subprocess.CompletedProcess] = subprocess.run, choice: str = "") -> tuple[int, int, int] | None:
    """The version of the Node.js Nova finds (see node_runtime), which then goes first on PATH for npx."""
    node = node_runtime.find(choice)
    if node is None:
        return None
    found = node_runtime.version(node, run)
    if found is not None:
        node_runtime.use(node)
    return found


def node_ok(version: tuple[int, int, int] | None) -> bool:
    if version is None:
        return False
    major = version[0]
    return any(version >= floor for floor in NODE_NEEDED if floor[0] == major) or version >= NODE_NEEDED[-1]


def mcp_config(platform: str = sys.platform) -> dict:
    """REA as Claude Code's only MCP server (on Windows npx is a .cmd file, which needs cmd /c to start)."""
    command, args = ("cmd", ["/c", "npx", "-y", REA_PACKAGE, "mcp"]) if platform == "win32" else ("npx", ["-y", REA_PACKAGE, "mcp"])
    return {"mcpServers": {"rea": {"command": command, "args": args}}}


def target_name(target: str) -> str:
    text = " ".join(str(target).split())[:200]
    name = re.sub(r"^https?://", "", text).rstrip("/\\")
    return (re.split(r"[\\/]", name)[-1] or name)[:60] or "target"


def _live(arguments: list[str], *, input: str, progress: Callable[[str], None], timeout: float,
          step_of: Callable[[dict], str] = progress_line, **options) -> subprocess.CompletedProcess:
    """Runs an engine and hands each step (step_of a JSON line) to progress() as it happens, not only at the end."""
    options.pop("capture_output", None)
    process = subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    errors: list[str] = []
    threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True).start()
    process.stdin.write(input)
    process.stdin.close()
    lines: list[str] = []
    timed_out = threading.Event()

    def stop() -> None:
        timed_out.set()
        process.kill()
    timer = threading.Timer(timeout, stop)
    timer.start()
    try:
        for line in process.stdout:
            lines.append(line)
            try:
                event = json.loads(line)
                step = step_of(event) if isinstance(event, dict) else ""
            except ValueError:
                step = ""
            if step:
                progress(step)
        process.wait()
    finally:
        timer.cancel()
    if timed_out.is_set():
        raise subprocess.TimeoutExpired(arguments, timeout)
    return subprocess.CompletedProcess(arguments, process.returncode, "".join(lines), "".join(errors))


def run(target: str, goal: str, folder: Path, command: str,
        runner: Callable[..., subprocess.CompletedProcess] | None = None,
        progress: Callable[[str], None] = lambda line: None) -> str:
    """Claude Code's report (with its blueprint block), or RuntimeError saying what went wrong. Its stream of steps
    goes to progress() as it works."""
    folder.mkdir(parents=True, exist_ok=True)
    config = folder / "rea-mcp.json"
    config.write_text(json.dumps(mcp_config()), encoding="utf-8")
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    on_the_plan = {name: value for name, value in os.environ.items() if name not in API_KEY_VARIABLES}
    task = f"Target: {target}\nWhat the owner wants to know: {goal or 'how it works, overall'}"
    live = runner is None
    if live:
        runner = lambda arguments, **options: _live(arguments, progress=progress, **options)  # noqa: E731
    try:
        result = runner([command, "-p", "--output-format", "stream-json", "--verbose", "--mcp-config", str(config),
                         "--strict-mcp-config", "--allowedTools", ALLOWED_TOOLS], input=INSTRUCTIONS + task,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(folder), env=on_the_plan,
                        timeout=TIMEOUT_SECONDS, **flags)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("the reverse engineering took more than 45 minutes") from exc
    except OSError as exc:
        raise RuntimeError(f"Claude Code couldn't start ({exc})") from exc
    report = ""
    for line in (result.stdout or "").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            step = progress_line(event)
            if step and not live:  # the live runner already passed it on
                progress(step)
            if event.get("type") == "result":
                report = str(event.get("result") or "").strip()
    if not report and result.stdout and not result.stdout.lstrip().startswith("{"):
        report = result.stdout.strip()  # a Claude Code that answered in plain text
    if result.returncode != 0 or not report:
        problem = (result.stderr or result.stdout or "").strip().splitlines()[-1:] or ["no answer"]
        raise RuntimeError(f"Claude Code stopped: {problem[0][:200]}")
    return report


# ---------- RAE: a website's API, captured and turned into a client ----------
RAE_PACKAGE = "reverse-api-engineer==0.17.0"  # pinned like REA
RAE_INSTALL = f"uv tool install {RAE_PACKAGE}  (or: pip install {RAE_PACKAGE})"
RAE_NODE_MAJOR = 18  # its browser is Playwright MCP, run with npx
CLIENT_LINES = 120  # how much of the client goes into the report; the whole file stays in the job folder
ENGINES = ("rea", "rae")


def find_rae() -> str | None:
    return shutil.which("reverse-api-engineer")


def is_web_address(target: str) -> bool:
    return re.match(r"https?://[^\s/]+\.[^\s]+", target.strip(), re.IGNORECASE) is not None


def rae_progress_line(event: dict) -> str:
    """One line for the live feed from RAE's --json-stream: the browser or file tool it's using, or its stage."""
    kind = event.get("event")
    if kind == "tool_start":
        name = str(event.get("name", "")).removeprefix("mcp__playwright__").removeprefix("browser_")
        detail = next((str(value) for value in (event.get("input") or {}).values() if isinstance(value, str)), "") \
            if isinstance(event.get("input"), dict) else ""
        return f"{name}: {' '.join(detail.split())[:90]}" if detail else name
    if kind == "progress":
        return str(event.get("message", "")).replace("_", " ")
    return ""


def run_rae(url: str, goal: str, folder: Path, command: str,
            runner: Callable[..., subprocess.CompletedProcess] | None = None,
            progress: Callable[[str], None] = lambda line: None) -> dict:
    """RAE's result ({run_id, script_path, har_path, mode, ...}), or RuntimeError saying what went wrong."""
    folder.mkdir(parents=True, exist_ok=True)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    on_the_plan = {name: value for name, value in os.environ.items() if name not in API_KEY_VARIABLES}
    prompt = (f"Capture the API behind this site and write a client for it. {goal or 'Cover its main data calls.'} "
              "Read-only: don't sign up, buy, post or change anything, and don't get past logins or CAPTCHAs.")
    if runner is None:
        runner = lambda arguments, **options: _live(arguments, progress=progress, step_of=rae_progress_line, **options)  # noqa: E731
    try:
        # --headless: RAE starts its own browser (with chrome-mcp too), so it never drives the owner's signed-in Chrome.
        result = runner([command, "agent", "--prompt", prompt, "--url", url, "--json-stream", "--headless",
                         "--output-dir", str(folder)], input="", capture_output=True, text=True, encoding="utf-8",
                        errors="replace", cwd=str(folder), env=on_the_plan, timeout=TIMEOUT_SECONDS, **flags)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("capturing the API took more than 45 minutes") from exc
    except OSError as exc:
        raise RuntimeError(f"reverse-api-engineer couldn't start ({exc})") from exc
    answer: dict = {}
    for line in (result.stdout or "").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and (event.get("event") == "result" or "schema_version" in event):
            answer = event
    if answer.get("status") == "ok" and answer.get("script_path"):
        return answer
    problem = answer.get("error") or ((result.stderr or "").strip().splitlines()[-1:] or ["no answer"])[0]
    raise RuntimeError(f"RAE stopped: {str(problem)[:200]}")


def rae_report(url: str, goal: str, answer: dict) -> str:
    """The report for outputs/ and the Library: where the client is, the endpoints it calls, and the client itself."""
    script = Path(str(answer["script_path"]))
    try:
        code = script.read_text(encoding="utf-8", errors="replace")
    except OSError:
        code = ""
    endpoints = sorted(set(re.findall(r"https?://[^\s'\"`)]+", code)))[:30]
    lines = code.splitlines()
    cost = (answer.get("usage") or {}).get("total_cost_usd")
    return "\n".join([
        f"API client for {url}, written by RAE from the site's own traffic.",
        f"Client: {script}",
        f"Recording: {answer.get('har_path') or 'none (this browser mode keeps no HAR)'}",
        f"Asked: {goal or 'its main data calls'}",
        "",
        "## Endpoints the client calls",
        *([f"- {endpoint}" for endpoint in endpoints] or ["- (built from the base address in the code below)"]),
        "",
        f"## The client{f' (first {CLIENT_LINES} of {len(lines)} lines)' if len(lines) > CLIENT_LINES else ''}",
        f"```{script.suffix.lstrip('.') or 'text'}",
        *lines[:CLIENT_LINES],
        "```",
        *([f"\nRun {answer.get('run_id')}" + (f", about ${cost:.2f} of plan usage." if isinstance(cost, (int, float)) else ".")]
          if answer.get("run_id") else []),
    ])


def rae_blueprint(answer: dict, report: str) -> dict:
    """A small blueprint for Rea's orbit view: the site, the captured traffic and the client, with the endpoints."""
    endpoints = [line[2:] for line in report.splitlines() if line.startswith("- http")]
    parts = [{"id": "site", "name": "The site", "kind": "external", "summary": "Browsed headless by RAE's agent.",
              "findings": []},
             {"id": "api", "name": "Its API", "kind": "network", "summary": f"{len(endpoints)} endpoints in the client.",
              "findings": endpoints[:8]},
             {"id": "client", "name": "API client", "kind": "logic", "summary": Path(str(answer["script_path"])).name,
              "findings": [str(answer["script_path"])]}]
    if answer.get("har_path"):
        parts.insert(1, {"id": "har", "name": "Recording", "kind": "data", "summary": "The traffic, as a HAR file.",
                         "findings": [str(answer["har_path"])]})
    links = [{"from": "site", "to": "api", "label": "calls"}, {"from": "api", "to": "client", "label": "wrapped by"}]
    return {"parts": parts, "links": links}


class ReverseEngineering:
    """save(title, text) -> Path keeps the report (outputs/); library(title, note) files it in the Library;
    done(title, result, ok) tells the owner. jobs keeps each job for Rea's screen, and notify(event, data) tells the
    screen as it goes ("rea_step" for each step, "rea_job" when a job starts or ends). A finished job also carries
    its rea_fit findings ("fit") and message ("fit_message"), and fit.json beside its blueprint."""

    def __init__(self, save: Callable[[str, str], Path], library: Callable[[str, str], None],
                 done: Callable[[str, str, bool], None], workspace: Path,
                 command: Callable[[], str | None] = find_claude,
                 node: Callable[[], tuple[int, int, int] | None] = node_version,
                 jobs: JobLog | None = None, notify: Callable[[str, dict], None] = lambda event, data: None,
                 rae: Callable[[], str | None] = find_rae) -> None:
        self.save, self.library, self.done, self.workspace = save, library, done, Path(workspace)
        self.command, self.node, self.rae = command, node, rae
        self.jobs = jobs or JobLog(self.workspace / "jobs.json")
        self.notify = notify
        self.running: list[str] = []

    def problem(self, engine: str = "rea") -> str:
        """Why that engine can't run on this PC right now ("" when it can)."""
        if engine == "rae":
            if self.rae() is None:
                return f"RAE (reverse-api-engineer) isn't installed: {RAE_INSTALL}, then run it once to sign in"
            found = self.node()
            if found is None or found[0] < RAE_NODE_MAJOR:
                return f"RAE's browser needs Node.js {RAE_NODE_MAJOR} or newer (the LTS from nodejs.org)"
            return ""
        if self.command() is None:
            return "Claude Code isn't installed on this PC (claude.com/product/claude-code)"
        found = self.node()
        if found is None:
            return ("Nova can't find Node.js (REA needs Node.js 22.23 or newer): install the LTS from nodejs.org, or "
                    "point Nova to node.exe in Settings → Need to → Reverse engineering")
        if not node_ok(found):
            return f"Node.js {'.'.join(map(str, found))} is too old for REA: it needs 22.23 or newer (the LTS from nodejs.org)"
        return ""

    def start(self, target: str, goal: str = "", engine: str = "rea") -> str:
        engine = engine if engine in ENGINES else "rea"
        if engine == "rae" and not is_web_address(target):
            return "RAE needs a web address (https://…): it captures a site's API. Use REA for apps, files and folders."
        problem = self.problem(engine)
        if problem:
            return f"Can't reverse engineer here: {problem}. Say that in one sentence."
        name = target_name(target)
        title = f"Reverse engineering {name}"
        folder = self.workspace / f"{datetime.now():%Y-%m-%d %H%M} {re.sub(r'[^A-Za-z0-9._ -]', '_', name)}"
        self.running.append(title)
        job = self.jobs.add("rea", title=name, target=str(target)[:300], goal=str(goal)[:300], engine=engine)
        self.notify("rea_job", {"job": job})
        command = self.rae() if engine == "rae" else self.command()
        threading.Thread(target=self._work, args=(job["id"], title, name, str(target), str(goal), folder, command, engine),
                         name="NovaReverseEngineering", daemon=True).start()
        if engine == "rae":
            return (f"Started capturing {name}'s API with RAE in the background (its own headless browser). The API "
                    "client and the report go to outputs/ and the Library under Reverse engineering. Tell the owner in "
                    "one sentence.")
        return (f"Started reverse engineering {name} with REA in the background (Claude Code on the owner's plan). "
                "The report goes to outputs/ and the Library under Reverse engineering. Tell the owner in one sentence.")

    def _report(self, engine: str, target: str, goal: str, folder: Path, command: str,
                step: Callable[[str], None]) -> tuple[str, dict]:
        if engine == "rae":
            answer = run_rae(target, goal, folder, command, progress=step)
            report = rae_report(target, goal, answer)
            return report, rae_blueprint(answer, report)
        return blueprint(run(target, goal, folder, command, progress=step))

    def _work(self, job_id: str, title: str, name: str, target: str, goal: str, folder: Path, command: str,
              engine: str = "rea") -> None:
        steps: list[str] = []

        def step(line: str) -> None:
            steps.append(line)
            self.notify("rea_step", {"id": job_id, "line": line})
        try:
            report, plan = self._report(engine, target, goal, folder, command, step)
            try:  # scoring must never fail the job: no fits is a fine answer
                fit = rea_fit.score_report(report, plan, target=name)
            except Exception:
                fit = {"findings": [], "message": "Fit scoring didn't run for this report."}
            path = self.save(title, f"Target: {target}\n\n{report}")
            folder.mkdir(parents=True, exist_ok=True)
            atomic_write(folder / "blueprint.json", json.dumps(plan, ensure_ascii=False, indent=1))
            rea_fit.write_fit(folder, fit)
            summary = "\n".join(report.splitlines()[:6])
            fit_line = f"Fit: {rea_fit.fit_summary(fit['findings'])}\n" if fit["findings"] else ""
            self.library(f"RE {name}", f"Target: {target}\nAsked: {goal or 'how it works'}\n"
                                       f"Full report: outputs/{path.name}\n"
                                       f"Blueprint: {len(plan['parts'])} parts (Rea screen)\n{fit_line}\n{summary}")
            job = self.jobs.update(job_id, status="done", report=str(path), output=f"outputs/{path.name}",
                                   summary=summary, blueprint=plan, steps=steps[-60:],
                                   fit=fit["findings"], fit_message=fit["message"],
                                   counts={"parts": len(plan["parts"])})
            self.done(title, f"outputs/{path.name}", True)
        except Exception as exc:
            job = self.jobs.update(job_id, status="failed", error=str(exc)[:300], steps=steps[-60:])
            self.done(title, str(exc), False)
        finally:
            self.running.remove(title)
        self.notify("rea_job", {"job": job})

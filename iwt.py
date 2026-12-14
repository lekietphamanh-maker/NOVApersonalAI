"""IWT (I Want This), in Faba: paste a repo, a link or an idea, and Nova dry-runs what self update would do with it.

Nothing is written or installed here. The check reads what self update would read (the repo's license, README and
activity; a page's text; your words) and runs the checks that can run before any code exists, the same ones the
real gates apply later:

- the never list (anti-bot bypass, CAPTCHA solving, plate reading, tracking people, uncensored models, real
  orders): refused, and self update won't take it;
- the license gate: MIT/Apache/BSD/ISC/0BSD/Unlicense may be copied (and credited), anything else is ideas only;
- the allow list: hosts it would need that Nova can't reach today;
- new packages, which the Docker sandbox would install and run with no network first;
- the locked zone (secrets, guards, trading, Shannon, the tests): auto mode leaves such changes as a proposal;
- fit with Nova's areas (rea_fit), and the repo's age, size and stars.

The report (pros, cons, a verdict, the plan) is kept in <vault>/auto/iwt/. "Enter self update" puts it on the
queue that auto mode on the laptop picks up within the hour (nosa_autorun.py iwt).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import nosa_egress
import nosa_finder
import rea_fit
from nosa_license import COPY_ALLOWED

GITHUB = "https://api.github.com"
FOLDER = "auto/iwt"
REPORTS_SHOWN = 20
STALE_DAYS = 365
POPULAR_STARS = 1000
BIG_REPO_KB = 50_000
TEXT_LIMIT = 12_000
SOCIAL = ("instagram.com", "facebook.com", "tiktok.com", "x.com", "twitter.com", "threads.net", "reddit.com",
          "youtube.com", "youtu.be", "linkedin.com")
URL = re.compile(r"https?://\S+")
PIP = re.compile(r"pip3? install\s+(?:-U\s+|--upgrade\s+)?([A-Za-z0-9_.\-]+)")
NPM = re.compile(r"npm (?:i|install)\s+(?:-[gD]\s+)?((?:@[\w.\-]+/)?[\w.\-]+)")
NEVER = (
    (re.compile(r"cloudflare bypass|bypass (?:cloudflare|anti-?bot|bot detection)|anti-?bot bypass|undetected[- ]chrome", re.I),
     "it gets past anti-bot protection"),
    (re.compile(r"captcha (?:solv|bypass|break)|solve captchas?|recaptcha solver", re.I), "it solves CAPTCHAs"),
    (re.compile(r"license plate|number plate|\balpr\b|\banpr\b", re.I), "it reads licence plates"),
    (re.compile(r"track (?:a |any )?(?:person|people|someone)|stalk|find (?:someone's|anyone's) (?:address|location)|"
                r"reverse phone lookup|breach(?:ed)? (?:data|dump)|leaked (?:passwords|credentials)", re.I),
     "it tracks or looks up people"),
    (re.compile(r"uncensored|abliterat|heretic", re.I), "it's an uncensored model"),
    (re.compile(r"live trading|place (?:real )?orders|broker api key", re.I), "it trades with real money"),
)
LOCKED = (
    (re.compile(r"\b(?:passwords?|api keys?|secrets?|credentials?|tokens?)\b", re.I), "secrets"),
    (re.compile(r"\b(?:permissions?|approvals?|sandbox(?:ing)?|guardrails?)\b", re.I), "the guards"),
    (re.compile(r"\b(?:trading|broker|portfolio)\b", re.I), "trading"),
    (re.compile(r"\b(?:pentest(?:ing)?|exploit|shannon)\b", re.I), "Shannon"),
)

Get = Callable[[str, str], bytes]  # (url, accept) -> body


@dataclass(frozen=True)
class Target:
    kind: str  # "repo", "page" or "idea"
    text: str
    repo: str = ""
    url: str = ""


def read_target(text: str) -> Target:
    text = text.strip()
    repo = rea_fit.extract_repo(text)
    if repo:
        return Target("repo", text, repo=repo.removesuffix(".git"))
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
        return Target("repo", text, repo=text)
    found = URL.search(text)
    return Target("page", text, url=found.group(0).rstrip(").,")) if found else Target("idea", text)


def report_id(text: str) -> str:
    return "iwt-" + hashlib.sha256(text.strip().lower().encode("utf-8")).hexdigest()[:10]


def _json(get: Get, url: str) -> dict[str, Any]:
    return json.loads(get(url, "application/vnd.github+json").decode("utf-8"))


def look_up_repo(repo: str, get: Get) -> dict[str, Any]:
    meta = _json(get, f"{GITHUB}/repos/{repo}")
    branch = meta.get("default_branch") or "main"
    commit = str(_json(get, f"{GITHUB}/repos/{repo}/commits/{branch}").get("sha", ""))
    try:
        readme = get(f"{GITHUB}/repos/{repo}/readme", "application/vnd.github.raw").decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - a repo without a README is still a repo
        readme = ""
    spdx = str((meta.get("license") or {}).get("spdx_id") or "")
    return {"name": meta.get("full_name") or repo, "description": meta.get("description") or "",
            "spdx": "" if spdx == "NOASSERTION" else spdx, "stars": int(meta.get("stargazers_count") or 0),
            "pushed": str(meta.get("pushed_at") or ""), "archived": bool(meta.get("archived")),
            "size_kb": int(meta.get("size") or 0), "commit": commit, "readme": readme[:TEXT_LIMIT],
            "url": f"https://github.com/{meta.get('full_name') or repo}"}


def _days_since(iso: str, now: datetime) -> int | None:
    try:
        then = datetime.fromisoformat(iso.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None
    return (now - then).days


def new_packages(text: str, known: str) -> list[str]:
    known_lower = known.lower()
    names = {name for name in PIP.findall(text) + NPM.findall(text) if name.lower() not in known_lower}
    return sorted(names)


def judge(target: Target, text: str, repo: dict[str, Any] | None, allow_list: set[str], known_packages: str,
          now: datetime) -> dict[str, Any]:
    """Pros, cons and the verdict, from what self update's gates would say."""
    pros: list[str] = []
    cons: list[str] = []
    whole = f"{target.text}\n{text}"
    refused = [why for pattern, why in NEVER if pattern.search(whole)]
    if refused:
        return {"pros": [], "cons": [f"On the never list: {reason}." for reason in refused], "verdict": "refused",
                "why": "Nova won't add this, in self update or any other way."}

    copy_ok = bool(repo) and repo["spdx"].upper() in COPY_ALLOWED
    if repo:
        if copy_ok:
            pros.append(f"{repo['spdx']} license: Nova may copy its code, credited in licenses/.")
        else:
            cons.append(f"{repo['spdx'] or 'No'} license: ideas only. Nova writes her own version and copies no code.")
        if repo["stars"] >= POPULAR_STARS:
            pros.append(f"{repo['stars']:,} stars: widely used.")
        age = _days_since(repo["pushed"], now)
        if repo["archived"]:
            cons.append("Archived by its owner: no fixes coming.")
        elif age is not None and age > STALE_DAYS:
            cons.append(f"Last changed {age} days ago.")
        if repo["size_kb"] > BIG_REPO_KB:
            cons.append(f"Big ({repo['size_kb'] // 1000} MB): only a small part can come in; the rest stays a proposal.")
    elif target.kind == "page" and any(urlparse(target.url).netloc.lower().removeprefix("www.").endswith(site) for site in SOCIAL):
        cons.append("A social media post: ideas only, and only what's public.")

    fits = rea_fit.score_report(whole)["findings"]
    if fits:
        pros.append("Fits Nova: " + ", ".join(f"{item['area']} (next to {item['improves']})" for item in fits[:3]) + ".")
    else:
        cons.append("Doesn't clearly match anything Nova does today.")

    hosts = nosa_egress.new_hosts(text, allow_list) if repo or target.kind == "page" else []
    hosts = [host for host in hosts if host not in {"github.com", "raw.githubusercontent.com"}]
    if hosts:
        cons.append(f"Would reach new hosts ({', '.join(hosts[:5])}): auto mode refuses them until you add them to "
                    "the allow list.")
    packages = new_packages(text, known_packages)
    if packages:
        cons.append(f"New packages ({', '.join(packages[:6])}): the sandbox installs and runs them with no network first.")
    # What the change is about, not every word of a README ("tokens" there usually means model tokens).
    about = f"{target.text}\n{repo['description'] if repo else ''}"
    locked = sorted({zone for pattern, zone in LOCKED if pattern.search(about)})
    if locked:
        cons.append(f"Touches the locked zone ({', '.join(locked)}): auto mode leaves it as a proposal for you.")

    if not fits:
        verdict, why = "skip", "It doesn't add to what Nova does."
    elif hosts or locked:
        verdict, why = "your call", "It fits, but it needs you: " + ("new hosts" if hosts else "the locked zone") + "."
    elif repo and repo["archived"]:
        verdict, why = "skip", "It fits, but nobody maintains it."
    else:
        verdict = "add it" if copy_ok or not repo else "add as an idea"
        why = "It fits and passes the checks that can run before any code exists."
    return {"pros": pros, "cons": cons, "verdict": verdict, "why": why}


def plan(target: Target, repo: dict[str, Any] | None, verdict: dict[str, Any]) -> list[str]:
    steps = []
    if repo:
        copy = repo["spdx"].upper() in COPY_ALLOWED
        steps.append(f"Fetch {repo['name']} at {repo['commit'][:10] or 'its latest commit'}; the writer sees "
                     + ("its code." if copy else "its README only."))
    steps += ["Claude Code writes the change on a branch of the live Nova, never touching the locked zone.",
              "Judges: off-limits, test lock, tests, UI record, brain safety and golden answers no worse.",
              "No new hosts, then the Docker sandbox (old and new side by side, no network), then the license gate.",
              "Passes: backup, merge, Nova restarts, your phone gets a line. Over 400 lines, 5 today or paused: "
              "it stays a proposal.",
              "Watched for 24 h; rolled back on its own if Nova gets worse."]
    if verdict["verdict"] == "your call":
        steps.append("Expected now: it stays a proposal until you decide (see the cons).")
    return steps


def markdown(report: dict[str, Any]) -> str:
    lines = [f"# IWT: {report['title']}", "", f"- Asked: {report['at']}", f"- Input: {report['input']}",
             f"- Verdict: **{report['verdict']}**: {report['why']}", ""]
    if report["summary"]:
        lines += [report["summary"], ""]
    lines += ["## Pros", ""] + [f"- {item}" for item in report["pros"] or ["(none)"]]
    lines += ["", "## Cons", ""] + [f"- {item}" for item in report["cons"] or ["(none)"]]
    lines += ["", "## What self update would do", ""] + [f"{n}. {step}" for n, step in enumerate(report["plan"], 1)]
    return "\n".join(lines) + "\n"


def check(text: str, vault: Path, checkout: Path, get: Get, read_page: Callable[[str, str], str],
          summarize: Callable[[str], str] | None = None, now: datetime | None = None) -> dict[str, Any]:
    """The dry run. read_page(html, url) -> the page's text. summarize(text) -> one paragraph from the local brain."""
    now = now or datetime.now()
    target = read_target(text)
    if not target.text:
        raise ValueError("Paste a repo, a link or an idea first.")
    repo, body = None, ""
    if target.kind == "page":
        body = read_page(get(target.url, "text/html").decode("utf-8", "replace"), target.url)[:TEXT_LIMIT]
        linked = rea_fit.extract_repo(body)
        if linked:  # a post or article about a repo: judge the repo too
            target = Target("page", target.text, repo=linked, url=target.url)
    if target.repo:
        repo = look_up_repo(target.repo, get)
        body = f"{body}\n{repo['description']}\n{repo['readme']}"
    allow_list = nosa_egress.load_allowed(vault) or nosa_egress.code_hosts(checkout)
    known = "\n".join(path.read_text(encoding="utf-8") for path in (checkout / "requirements.txt", checkout / "package.json")
                      if path.exists())
    verdict = judge(target, body, repo, allow_list, known, now)
    summary = ""
    if summarize and verdict["verdict"] != "refused":
        try:
            summary = summarize(f"{target.text}\n{body}"[:TEXT_LIMIT]).strip()
        except Exception:  # noqa: BLE001 - the summary is a nicety; the report stands without it
            summary = ""
    title = (repo["name"] if repo else target.url or target.text)[:80]
    report = {"id": report_id(target.text), "title": title, "input": target.text[:500], "kind": target.kind,
              "at": now.isoformat(timespec="minutes"), "summary": summary or (repo or {}).get("description", ""),
              "source": {"url": repo["url"], "commit": repo["commit"], "spdx": repo["spdx"]} if repo else None,
              "plan": plan(target, repo, verdict), "queued": False, **verdict}
    save(vault, report)
    return report


def save(vault: Path, report: dict[str, Any]) -> None:
    folder = vault / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{report['id']}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (folder / f"{report['id']}.md").write_text(markdown(report), encoding="utf-8")


def reports(vault: Path, limit: int = REPORTS_SHOWN) -> list[dict[str, Any]]:
    found = []
    for path in (vault / FOLDER).glob("iwt-*.json"):
        try:
            found.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(found, key=lambda report: report.get("at", ""), reverse=True)[:limit]


def enter_self_update(vault: Path, report_id_: str, shared: Path | None = None, pc: str = "") -> str:
    """Queues a checked report for auto mode, here and, with a shared folder, for the other PC. Returns what happens next."""
    path = vault / FOLDER / f"{report_id_}.json"
    if not re.fullmatch(r"iwt-[0-9a-f]{10}", report_id_) or not path.exists():
        raise ValueError("Check it first: there's no report to send.")
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["verdict"] == "refused":
        raise ValueError("This one is on the never list, so self update won't take it.")
    detail = (f"The owner wants this in Nova: {report['title']}.\n{report['summary']}\n"
              f"Their words: {report['input']}\nWhy it fits: {' '.join(report['pros'])}\n"
              f"Watch out for: {' '.join(report['cons'])}\n"
              "Add it the way Nova's code already does things, as small as it can be.")
    entry = {"id": report["id"], "title": report["title"], "detail": detail, "source": report["source"]}
    nosa_finder.queue_iwt(vault, entry)
    if shared is not None:
        nosa_finder.send_iwt(shared, pc, entry)
    save(vault, {**report, "queued": True})
    if (vault / nosa_egress.ALLOWED_FILE).exists():
        return "Queued. Auto mode picks it up within the hour; the Changes tab in Memo's Library shows how it went."
    if shared is not None:
        return ("Sent to your other PC through the shared folder. Once it syncs, auto mode there picks it up within "
                "the hour; the Changes tab in Memo's Library shows how it went.")
    return (f"Queued in {vault}, but auto mode doesn't run on this PC. Turn on Settings → Share with my other PC "
            "here and on the laptop, and send it again.")

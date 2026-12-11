"""The daily watch in the brief: what changed in the apps Nova runs beside her (God's Eye View, Shadowbroker) and
official news for Wilmington, NC. Read-only: Nova never updates an app by herself; when the installed copy is behind,
the brief says so and the owner updates it from Advance mode.

- Each app's GitHub repo: its newest release, and the commits of the last day (GitHub's public API, no key).
- Official sources: US National Weather Service alerts for Wilmington, and the City of Wilmington's and New Hanover
  County's own news pages (their sites' RSS feeds).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import companion_apps
import daily_brief
import page_reader

WILMINGTON_POINT = "34.2257,-77.9447"
OFFICIAL_FEEDS = (
    ("City of Wilmington", "https://www.wilmingtonnc.gov/RSSFeed.aspx?ModID=1&CID=All-newsflash.xml"),
    ("New Hanover County", "https://www.nhcgov.com/RSSFeed.aspx?ModID=1&CID=All-newsflash.xml"),
)
MAX_COMMITS = 5


def _json(fetch: Callable[[str], bytes], url: str) -> Any:
    return json.loads(fetch(url))


def repo_news(app: companion_apps.ComposeApp, installed: dict[str, str], now: datetime,
              fetch: Callable[[str], bytes]) -> dict[str, Any]:
    """One app's day on GitHub: new commits, the newest release, and whether this PC's copy is behind."""
    since = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    commits = _json(fetch, f"https://api.github.com/repos/{app.repo}/commits?sha={app.branch}&since={since}&per_page=30")
    items = [{"title": str(item.get("commit", {}).get("message", "")).splitlines()[0][:160],
              "about": str(item.get("commit", {}).get("author", {}).get("name", ""))[:60],
              "url": str(item.get("html_url", ""))} for item in commits if isinstance(item, dict)]
    try:
        release = _json(fetch, f"https://api.github.com/repos/{app.repo}/releases/latest")
        newest = {"title": f"Release {release.get('tag_name', '')}: {release.get('name') or ''}".strip(": "),
                  "about": str(release.get("published_at", ""))[:10], "url": str(release.get("html_url", ""))}
    except (OSError, ValueError):  # some projects don't publish GitHub releases
        newest = None
    head = str(commits[0].get("sha", "")) if commits and isinstance(commits[0], dict) else ""
    behind = bool(installed.get("sha")) and bool(head) and installed["sha"] != head
    return {"name": app.name, "repo": app.repo, "count": len(items), "commits": items[:MAX_COMMITS], "release": newest,
            "installed": bool(installed), "update": behind}


def weather_alerts(fetch: Callable[[str], bytes]) -> list[dict[str, str]]:
    data = _json(fetch, f"https://api.weather.gov/alerts/active?point={WILMINGTON_POINT}")
    alerts = []
    for feature in data.get("features", [])[:6]:
        info = feature.get("properties", {})
        alerts.append({"title": str(info.get("headline") or info.get("event") or "Weather alert")[:200],
                       "about": str(info.get("areaDesc", ""))[:160], "url": str(info.get("@id") or info.get("id") or "")})
    return alerts


def build(apps_root: Path, fetch: Callable[[str], bytes] | None = None, now: datetime | None = None) -> dict[str, Any]:
    """Everything for today's watch; one source failing never stops the others."""
    fetch = fetch or (lambda url: page_reader.fetch(url, "application/json, application/rss+xml, */*"))
    now = now or datetime.now(timezone.utc)
    watch: dict[str, Any] = {"apps": [], "official": [], "alerts": [], "errors": []}
    for app in companion_apps.APPS.values():
        try:
            watch["apps"].append(repo_news(app, companion_apps.version(app, apps_root), now, fetch))
        except (OSError, ValueError) as exc:
            watch["errors"].append(f"{app.name} on GitHub: {exc}")
    try:
        watch["alerts"] = weather_alerts(fetch)
    except (OSError, ValueError) as exc:
        watch["errors"].append(f"weather alerts: {exc}")
    for source, url in OFFICIAL_FEEDS:
        try:
            watch["official"] += [{**item, "source": source} for item in daily_brief.parse_news(fetch(url), 4)]
        except OSError as exc:
            watch["errors"].append(f"{source}: {exc}")
    return watch


def as_text(watch: dict[str, Any] | None) -> list[str]:
    """For the model, inside the brief's text."""
    if not watch:
        return []
    lines = ["Watch (apps beside Nova, and official Wilmington news):"]
    for app in watch.get("apps", []):
        state = " — an update is available (Advance mode → Update)" if app.get("update") else ""
        lines.append(f"- {app['name']}: {app['count']} new commits today{state}"
                     + (f"; {app['release']['title']}" if app.get("release") else ""))
        lines += [f"  - {item['title']}" for item in app.get("commits", [])]
    lines += [f"- Weather alert: {item['title']}" for item in watch.get("alerts", [])]
    lines += [f"- {item['source']}: {item['title']}" for item in watch.get("official", [])]
    return lines

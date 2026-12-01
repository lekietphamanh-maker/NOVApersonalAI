"""Nova's God's Eye: live things on the satellite map, from keyless public feeds (the same ones God's Eye View uses,
github.com/bilawalsidhu/gods-eye-view, MIT). Nova's server fetches them; the HUD draws them.

- flights: aircraft near a point, from adsb.lol (community ADS-B receivers), military ones flagged;
- satellites: orbital elements (TLE) from CelesTrak, kept on disk for 6 hours (CelesTrak asks for no more than
  that); the HUD works out where each one is every second with satellite.js (SGP4), like God's Eye View does.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable
from urllib.request import Request, urlopen

USER_AGENT = "Nova-Gods-Eye/1.0 (personal use)"
MAX_RADIUS_NM = 250
MAX_FLIGHTS = 1500
TLE_HOURS = 6
SATELLITE_GROUPS = {"stations": "Space stations", "visual": "Brightest", "resource": "Earth imaging",
                    "weather": "Weather", "gps-ops": "GPS", "starlink": "Starlink"}
MILITARY_FLAG = 1  # adsb.lol dbFlags bit


def _fetch(url: str, timeout: int = 20) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as response:
        return response.read(30_000_000)


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def flights(lat: float, lon: float, radius_nm: float, fetch: Callable[[str], bytes] = _fetch) -> list[dict[str, Any]]:
    """Aircraft within radius_nm of a point: where, how high, how fast, which way. Those on the ground are left out."""
    radius = int(max(5, min(MAX_RADIUS_NM, radius_nm)))
    data = json.loads(fetch(f"https://api.adsb.lol/v2/point/{lat:.4f}/{lon:.4f}/{radius}"))
    found = []
    for craft in data.get("ac") or []:
        here_lat, here_lon, altitude = _number(craft.get("lat")), _number(craft.get("lon")), craft.get("alt_baro")
        if here_lat is None or here_lon is None or altitude == "ground":
            continue
        found.append({"id": str(craft.get("hex", ""))[:8], "call": str(craft.get("flight") or "").strip()[:10],
                      "type": str(craft.get("t") or "")[:8], "reg": str(craft.get("r") or "")[:10],
                      "lat": round(here_lat, 5), "lon": round(here_lon, 5), "alt": _number(altitude) or 0,
                      "speed": _number(craft.get("gs")) or 0, "track": _number(craft.get("track")) or 0,
                      "military": bool((craft.get("dbFlags") or 0) & MILITARY_FLAG),
                      "emergency": str(craft.get("emergency") or "none") not in ("none", "")})
        if len(found) >= MAX_FLIGHTS:
            break
    return found


def satellites(group: str, folder: Path, fetch: Callable[[str], bytes] = _fetch) -> list[dict[str, str]]:
    """One group's orbital elements: name and the two TLE lines each."""
    if group not in SATELLITE_GROUPS:
        raise ValueError(f"no satellite group “{group}”")
    path = folder / f"tle-{group}.txt"
    try:
        fresh = time.time() - path.stat().st_mtime < TLE_HOURS * 3600
    except OSError:
        fresh = False
    if not fresh:
        try:
            text = fetch(f"https://celestrak.org/NORAD/elements/gp.php?GROUP={group}&FORMAT=tle").decode("utf-8", "replace")
            if "1 " in text:
                folder.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
        except OSError:
            if not path.exists():
                raise
    lines = [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    found = []
    for index in range(0, len(lines) - 2, 3):
        name, one, two = lines[index:index + 3]
        if one.startswith("1 ") and two.startswith("2 "):
            found.append({"name": name.strip()[:40], "line1": one[:69], "line2": two[:69]})
    return found

"""The satellite map's pictures: map tiles served to the HUD from Nova's own server, so the page never talks to a
map site itself (its security policy stays "this PC only") and nothing else on the web can use Nova as a tile proxy.

Where a tile comes from, in order:
1. an offline area kept on this PC (Wilmington, NC first): USGS aerial photos (NAIP, public domain, ~0.6 m),
   stored once in an MBTiles file, so the map works there with no internet;
2. a copy kept on disk, for the public-domain sources (USGS, NASA, the US weather radar);
3. the source itself. Esri's imagery and labels are kept in memory only: their terms don't allow storing them.
"""
from __future__ import annotations

import collections
import math
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.error import HTTPError
from urllib.request import Request, urlopen

USER_AGENT = "Nova-Satellite-Map/1.0 (personal use)"
MEMORY_TILES = 3000           # Esri tiles kept in memory (about 60 MB)
DISK_DAYS = 30                # public-domain tiles on disk are fetched again after this
RADAR_SECONDS = 300           # the radar is a new picture every 5 minutes
PACK_PAUSE = 0.15             # seconds between downloads of an offline area: polite to USGS


@dataclass(frozen=True)
class Source:
    url: str                  # {z} {x} {y}, and {date} for the NASA daily picture
    kind: str                 # jpg | png
    keep: str                 # disk | memory | radar
    credit: str
    max_zoom: int = 19


SOURCES: dict[str, Source] = {
    "imagery": Source("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                      "jpg", "memory", "Imagery © Esri, Maxar, Earthstar Geographics", 19),
    "usgs": Source("https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}",
                   "jpg", "disk", "USGS The National Map (public domain)", 18),
    "labels": Source("https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/"
                     "MapServer/tile/{z}/{y}/{x}", "png", "memory", "Labels © Esri", 19),
    "roads": Source("https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/"
                    "tile/{z}/{y}/{x}", "png", "memory", "Roads © Esri", 19),
    "daily": Source("https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Terra_CorrectedReflectance_TrueColor/"
                    "default/{date}/GoogleMapsCompatible_Level9/{z}/{y}/{x}.jpg", "jpg", "disk",
                    "NASA GIBS, MODIS Terra (public domain)", 9),
    "radar": Source("https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-900913/{z}/{x}/{y}.png",
                    "png", "radar", "NEXRAD radar via Iowa Environmental Mesonet", 12),
}
CONTENT_TYPE = {"jpg": "image/jpeg", "png": "image/png"}
MISSING_ZOOM = 20             # this many tiles in a row the source doesn't have: it has no photos at that zoom


@dataclass(frozen=True)
class Area:
    """One box of an offline area, downloaded from zoom `low` to `high`."""
    west: float
    south: float
    east: float
    north: float
    low: int
    high: int


@dataclass(frozen=True)
class Pack:
    id: str
    name: str
    areas: tuple[Area, ...]
    center: tuple[float, float]  # lon, lat
    roads_city: str              # routes.keep_city: its roads too, so routes there work offline


PACKS: dict[str, Pack] = {
    "wilmington-nc": Pack(
        "wilmington-nc", "Wilmington, NC",
        # New Hanover County at street level, the city itself at house level. A zoom USGS has no photos for is
        # skipped; the map then zooms further in on the closest pictures it has.
        (Area(-78.03, 33.95, -77.71, 34.40, 10, 17), Area(-77.98, 34.13, -77.82, 34.30, 18, 18)),
        (-77.89, 34.21), "Wilmington, North Carolina"),
}


def tile_xy(lon: float, lat: float, zoom: int) -> tuple[int, int]:
    n = 2 ** zoom
    lat = max(-85.0511, min(85.0511, lat))
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return min(n - 1, max(0, x)), min(n - 1, max(0, y))


def area_tiles(area: Area) -> Iterator[tuple[int, int, int]]:
    for zoom in range(area.low, area.high + 1):
        x0, y0 = tile_xy(area.west, area.north, zoom)
        x1, y1 = tile_xy(area.east, area.south, zoom)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                yield zoom, x, y


def pack_size(pack: Pack) -> int:
    return sum(1 for area in pack.areas for _tile in area_tiles(area))


def daily_date(text: str) -> str:
    """The NASA picture's day: yyyy-mm-dd within the last 60 days, else yesterday (today's is still coming in)."""
    yesterday = date.today() - timedelta(days=1)
    try:
        wanted = date.fromisoformat(text)
    except ValueError:
        return yesterday.isoformat()
    return wanted.isoformat() if yesterday - timedelta(days=60) <= wanted <= yesterday else yesterday.isoformat()


class MBTiles:
    """An offline area on disk: the MBTiles format (SQLite, rows flipped "TMS" style), one file per area."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS tiles (zoom_level INTEGER, tile_column INTEGER, tile_row INTEGER, "
                       "tile_data BLOB, PRIMARY KEY (zoom_level, tile_column, tile_row))")
            db.execute("CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def get(self, z: int, x: int, y: int) -> bytes | None:
        with self._lock, self._connect() as db:
            row = db.execute("SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                             (z, x, 2 ** z - 1 - y)).fetchone()
        return row[0] if row else None

    def put(self, z: int, x: int, y: int, data: bytes) -> None:
        with self._lock, self._connect() as db:
            db.execute("INSERT OR REPLACE INTO tiles VALUES (?, ?, ?, ?)", (z, x, 2 ** z - 1 - y, data))

    def count(self) -> int:
        with self._lock, self._connect() as db:
            return db.execute("SELECT COUNT(*) FROM tiles").fetchone()[0]

    def set_meta(self, values: dict[str, str]) -> None:
        with self._lock, self._connect() as db:
            db.executemany("INSERT OR REPLACE INTO metadata VALUES (?, ?)", list(values.items()))


class TileStore:
    """Tiles for the HUD. fetch: (url) -> bytes, replaced in tests."""

    def __init__(self, folder: Path, fetch: Callable[[str], bytes] | None = None) -> None:
        self.folder = folder
        self._fetch = fetch or _download
        self._memory: collections.OrderedDict[str, bytes] = collections.OrderedDict()
        self._lock = threading.Lock()
        self._packs: dict[str, MBTiles] = {}
        self.jobs: dict[str, dict[str, Any]] = {}

    # ---------- the offline areas ----------

    def pack(self, pack_id: str) -> MBTiles:
        if pack_id not in self._packs:
            self._packs[pack_id] = MBTiles(self.folder / "areas" / f"{pack_id}.mbtiles")
        return self._packs[pack_id]

    def kept_packs(self) -> list[str]:
        return [pack_id for pack_id in PACKS if (self.folder / "areas" / f"{pack_id}.mbtiles").exists()]

    def _from_packs(self, z: int, x: int, y: int) -> bytes | None:
        for pack_id in self.kept_packs():
            data = self.pack(pack_id).get(z, x, y)
            if data:
                return data
        return None

    def packs_state(self) -> list[dict[str, Any]]:
        states = []
        for pack in PACKS.values():
            total = pack_size(pack)
            have = self.pack(pack.id).count() if pack.id in self.kept_packs() else 0
            job = self.jobs.get(pack.id, {})
            states.append({"id": pack.id, "name": pack.name, "tiles": total, "have": have,
                           "megabytes": round(total * 0.022), "running": bool(job.get("running")),
                           "error": job.get("error", ""), "center": list(pack.center)})
        return states

    def download_pack(self, pack_id: str, on_progress: Callable[[], None], stop: threading.Event) -> None:
        """Every tile of the area that isn't kept yet (so it picks up where it stopped). Runs on a thread."""
        pack = PACKS[pack_id]
        store = self.pack(pack_id)
        job = self.jobs[pack_id] = {"running": True, "error": ""}
        store.set_meta({"name": pack.name, "format": "jpg", "attribution": SOURCES["usgs"].credit,
                        "bounds": ",".join(str(value) for value in (pack.areas[0].west, pack.areas[0].south,
                                                                     pack.areas[0].east, pack.areas[0].north))})
        failures, missing, skip_zoom, last_report = 0, 0, -1, 0.0
        try:
            for area in pack.areas:
                for z, x, y in area_tiles(area):
                    if stop.is_set():
                        return
                    if z == skip_zoom or store.get(z, x, y):
                        continue
                    try:
                        store.put(z, x, y, self._fetch(source_url("usgs", z, x, y)))
                        failures = missing = 0
                    except HTTPError as exc:  # no photo here: past USGS's deepest zoom, or off the coast
                        missing += 1
                        if missing >= MISSING_ZOOM:
                            skip_zoom, missing = z, 0
                        if exc.code >= 500:
                            failures += 1
                    except OSError:
                        failures += 1
                    if failures >= 8:  # the site is down or the PC is offline: stop, keep what's here
                        raise OSError("USGS stopped answering; the download picks up where it stopped next time")
                    time.sleep(PACK_PAUSE)
                    if time.monotonic() - last_report > 2:
                        last_report = time.monotonic()
                        on_progress()
        except OSError as exc:
            job["error"] = str(exc)[:200]
        finally:
            job["running"] = False
            on_progress()

    # ---------- serving ----------

    def get(self, source: str, z: int, x: int, y: int, day: str = "") -> tuple[bytes, str] | None:
        spec = SOURCES.get(source)
        if spec is None or not 0 <= z <= spec.max_zoom or not (0 <= x < 2 ** z and 0 <= y < 2 ** z):
            return None
        ctype = CONTENT_TYPE[spec.kind]
        if source in ("imagery", "usgs"):  # a kept offline area wins: it works with no internet
            kept = self._from_packs(z, x, y)
            if kept:
                return kept, "image/jpeg"
        key = f"{source}/{daily_date(day) if source == 'daily' else ''}/{z}/{x}/{y}"
        if spec.keep == "memory":
            with self._lock:
                if key in self._memory:
                    self._memory.move_to_end(key)
                    return self._memory[key], ctype
        else:
            path = self.folder / "cache" / f"{key.replace('//', '/')}.{spec.kind}"
            max_age = RADAR_SECONDS if spec.keep == "radar" else DISK_DAYS * 86400
            try:
                if time.time() - path.stat().st_mtime < max_age:
                    return path.read_bytes(), ctype
            except OSError:
                pass
        try:
            data = self._fetch(source_url(source, z, x, y, day))
        except OSError:
            if source == "imagery":  # Esri out of reach: the public USGS photos for the US
                return self.get("usgs", z, x, y) if z <= SOURCES["usgs"].max_zoom else None
            return None
        if spec.keep == "memory":
            with self._lock:
                self._memory[key] = data
                while len(self._memory) > MEMORY_TILES:
                    self._memory.popitem(last=False)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return data, ctype


def source_url(source: str, z: int, x: int, y: int, day: str = "") -> str:
    return SOURCES[source].url.format(z=z, x=x, y=y, date=daily_date(day))


def _download(url: str) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=20) as response:
        data = response.read(4_000_000)
    if not data:
        raise OSError("empty tile")
    return data


TILE_PATH = re.compile(r"^/tiles/([a-z]+)/(\d{1,2})/(\d{1,7})/(\d{1,7})$")


def parse_tile_path(path: str) -> tuple[str, int, int, int] | None:
    found = TILE_PATH.match(path)
    if not found:
        return None
    return found.group(1), int(found.group(2)), int(found.group(3)), int(found.group(4))


def credits() -> dict[str, str]:
    return {name: source.credit for name, source in SOURCES.items()}

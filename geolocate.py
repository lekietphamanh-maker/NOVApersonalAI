"""Geo's photo locator: where a photo was taken, read from what is in it (signs, roads, buildings, plants, land).

The idea is Revern's; this code is Nova's own. The photo stays in memory: it is cleaned (EXIF, including any GPS, is
stripped before anything looks at it), shown to the vision model on this PC, and to Claude only when the owner says
yes out loud. People are never evidence: faces, bodies and number plates are dropped from every answer, so the
locator says where a place is, never who was there.

The code, not the model, decides how sure the answer is: a pin closer than 250 m needs at least two independent kinds
of evidence, otherwise it widens to "nearby".
"""
from __future__ import annotations

import base64
import io
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

# The twelve kinds of evidence a place leaves in a photo. Each answer's evidence must be one of these.
EVIDENCE_TYPES = {
    "text": "Writing on signs, shops or streets",
    "language": "Language or script",
    "landmark": "A known building or monument",
    "architecture": "Building style and materials",
    "road_markings": "Road lines, kerbs and road signs",
    "driving_side": "Which side traffic drives on",
    "street_furniture": "Poles, bollards, street lights, mailboxes",
    "vegetation": "Trees and plants",
    "terrain": "Mountains, coast, soil, water",
    "climate": "Weather, light and sun angle",
    "businesses": "Shop chains and brands",
    "infrastructure": "Power lines, rails, bridges",
}
# Never evidence, whatever the model says: the locator finds places, not people.
NOT_EVIDENCE = re.compile(
    r"\b(faces?|facial|persons?|people|man|men|woman|women|child(?:ren)?|kids?|bod(?:y|ies)|skin|hair|tattoos?|"
    r"clothes|clothing|outfits?|wearing|selfie|(?:number|license|licence|registration) ?plates?|plate numbers?)\b",
    re.IGNORECASE)

EXACT_KM = 0.25        # under this the pin is "exact"... if two kinds of evidence agree
NEARBY_KM = 10.0
AREA_KM = 1000.0
WIDENED_KM = 1.0       # an "exact" pin with one kind of evidence becomes this wide
MIN_RADIUS_KM = 0.03
MAX_PHOTO_BYTES = 20_000_000
FORMATS = {"JPEG": "JPG", "PNG": "PNG", "WEBP": "WEBP"}
LONGEST_SIDE = 1280    # what the models see: enough for signs, quick on a CPU
GPS_IFD = 0x8825


@dataclass(frozen=True)
class Evidence:
    kind: str       # one of EVIDENCE_TYPES
    clue: str       # what is in the photo
    suggests: str   # what that says about the place


@dataclass(frozen=True)
class Located:
    tier: str                       # exact, nearby, area or unknown
    lat: float | None = None
    lon: float | None = None
    radius_km: float | None = None
    evidence: tuple[Evidence, ...] = ()
    place: str = ""                 # named by OpenStreetMap
    guess: str = ""                 # the model's own words for the place
    widened: bool = False           # the 250 m rule widened it
    dropped: int = 0                # evidence thrown out (people, plates, unknown kinds)
    brain: str = ""

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = [{**asdict(item), "label": EVIDENCE_TYPES[item.kind]} for item in self.evidence]
        return data


@dataclass(frozen=True)
class Photo:
    jpeg: bytes = field(repr=False)
    had_gps: bool
    format: str


def from_data_url(text: str) -> bytes:
    """The bytes of a pasted or dropped picture (a data: URL or plain base64)."""
    try:
        return base64.b64decode(str(text).split(",", 1)[-1], validate=True)
    except ValueError as exc:
        raise ValueError("that isn't a picture") from exc


def prepare(data: bytes) -> Photo:
    """A JPG, PNG or WEBP made ready to look at: turned upright, shrunk, and re-saved with no EXIF (so no GPS and no
    camera details go anywhere). had_gps says whether the original carried a location."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data:
        raise ValueError("the photo is empty")
    if len(data) > MAX_PHOTO_BYTES:
        raise ValueError("the photo is over 20 MB")
    try:
        image = Image.open(io.BytesIO(data))
        kind = image.format or ""
        if kind not in FORMATS:
            raise ValueError("only JPG, PNG and WEBP photos can be located")
        had_gps = bool(image.getexif().get_ifd(GPS_IFD))
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("that file isn't a photo Nova can open") from exc
    image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=88)  # no exif= argument: nothing of the original's metadata is written
    return Photo(out.getvalue(), had_gps, FORMATS[kind])


GPS_WARNING = ("This photo carries GPS coordinates in its file. Nova removed them before looking and didn't use them, "
               "but anyone you send the original to can read exactly where it was taken.")

PROMPT = (
    "Where in the world was this photo taken? Work like a geolocation expert, from the place itself.\n"
    "Evidence may only be about the place: " + ", ".join(EVIDENCE_TYPES) + ". "
    "Never use people: no faces, bodies, clothing, and never number plates. Don't mention anyone in the photo.\n"
    "Give each clue you see, what it suggests, then your best single guess: the place in words, its latitude and "
    "longitude, and radius_km: how far off you could honestly be (0.1 for a known landmark you can name, 5 for a town, "
    "300 for a region, 3000 for a continent). If there is nothing to go on, give an empty evidence list.\n"
    "Answer only with JSON: {\"evidence\": [{\"kind\": one of the kinds above, \"clue\": \"...\", \"suggests\": \"...\"}], "
    "\"place\": \"...\", \"lat\": number, \"lon\": number, \"radius_km\": number}")

SCHEMA = {
    "type": "object",
    "properties": {
        "evidence": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": list(EVIDENCE_TYPES)}, "clue": {"type": "string"},
            "suggests": {"type": "string"}}, "required": ["kind", "clue", "suggests"]}},
        "place": {"type": "string"}, "lat": {"type": "number"}, "lon": {"type": "number"},
        "radius_km": {"type": "number"},
    },
    "required": ["evidence", "place", "lat", "lon", "radius_km"],
}


def parse_answer(raw: Any) -> dict[str, Any]:
    """The model's JSON, also when it is wrapped in prose or a code fence. {} when there is none."""
    if isinstance(raw, dict):
        return raw
    text = str(raw or "")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        found = json.loads(text[start:end + 1])
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def clean_evidence(items: Any) -> tuple[tuple[Evidence, ...], int]:
    """The evidence that may count, and how many items were dropped (people, plates, unknown kinds, repeats)."""
    kept: list[Evidence] = []
    dropped = 0
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            dropped += 1
            continue
        kind = str(item.get("kind") or "").strip().lower().replace(" ", "_")
        clue = " ".join(str(item.get("clue") or "").split())[:200]
        suggests = " ".join(str(item.get("suggests") or "").split())[:200]
        if kind not in EVIDENCE_TYPES or not clue or NOT_EVIDENCE.search(f"{clue} {suggests}"):
            dropped += 1
            continue
        if any(seen.kind == kind and seen.clue.lower() == clue.lower() for seen in kept):
            dropped += 1
            continue
        kept.append(Evidence(kind, clue, suggests))
    return tuple(kept), dropped


def tier_for(radius_km: float) -> str:
    if radius_km < EXACT_KM:
        return "exact"
    if radius_km <= NEARBY_KM:
        return "nearby"
    if radius_km <= AREA_KM:
        return "area"
    return "unknown"


def judge(answer: dict[str, Any], brain: str = "") -> Located:
    """How sure the answer may be, by Nova's rules rather than the model's confidence."""
    evidence, dropped = clean_evidence(answer.get("evidence"))
    lat, lon, radius = _number(answer.get("lat")), _number(answer.get("lon")), _number(answer.get("radius_km"))
    guess = " ".join(str(answer.get("place") or "").split())[:120]
    if NOT_EVIDENCE.search(guess):
        guess = ""
    if not evidence or lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return Located("unknown", evidence=evidence, guess=guess, dropped=dropped, brain=brain)
    radius = max(MIN_RADIUS_KM, radius if radius is not None and radius > 0 else AREA_KM)
    widened = radius < EXACT_KM and len({item.kind for item in evidence}) < 2
    if widened:
        radius = WIDENED_KM
    tier = tier_for(radius)
    if tier == "unknown":
        return Located("unknown", round(lat, 4), round(lon, 4), round(radius, 2), evidence, guess=guess,
                       dropped=dropped, brain=brain)
    return Located(tier, round(lat, 5), round(lon, 5), round(radius, 3), evidence, guess=guess, widened=widened,
                   dropped=dropped, brain=brain)


def ask_local(base_url: str, model: str, jpeg: bytes, chat: Callable[..., Any] | None = None, timeout: int = 300) -> dict[str, Any]:
    """The vision model on this PC, held to SCHEMA by Ollama's structured output."""
    if chat is None:
        from agent import _http_json as chat
    response = chat(f"{base_url}/api/chat", {
        "model": model, "stream": False, "keep_alive": "10m", "format": SCHEMA,
        "messages": [{"role": "user", "content": PROMPT, "images": [base64.b64encode(jpeg).decode()]}],
        "options": {"temperature": 0.1, "num_predict": 700}}, timeout=timeout)
    return parse_answer(response.get("message", {}).get("content", ""))


def zoom_for(tier: str) -> int:
    """How fine a place name OpenStreetMap should give: a street for an exact pin, a town nearby, a region for an area."""
    return {"exact": 18, "nearby": 13, "area": 6}.get(tier, 3)


def name_place(located: Located, get_json: Callable[[str], Any] | None = None) -> str:
    """The place's name from OpenStreetMap's Nominatim, as fine as the tier allows. "" when it can't be reached."""
    if located.lat is None or located.lon is None or located.tier == "unknown":
        return ""
    from urllib.parse import urlencode
    if get_json is None:
        from location import _get_json as get_json
    try:
        payload = get_json("https://nominatim.openstreetmap.org/reverse?" + urlencode(
            {"lat": f"{located.lat:.5f}", "lon": f"{located.lon:.5f}", "format": "jsonv2",
             "zoom": zoom_for(located.tier), "accept-language": "en"}))
    except Exception:  # offline or rate-limited: the coordinates and the model's guess still stand
        return ""
    name = str(payload.get("display_name", "")) if isinstance(payload, dict) else ""
    return ", ".join(part.strip() for part in name.split(",")[:4] if part.strip())


def spoken(located: Located) -> str:
    """What Geo says about the result."""
    where = located.place or located.guess
    if located.tier == "unknown":
        if where:
            return f"I can't pin this one down. My loose guess is {where}, but there isn't enough in the photo to trust it."
        return "I can't tell where this was taken: there's nothing in the photo that points to a place."
    kinds = sorted({EVIDENCE_TYPES[item.kind].split(",")[0].lower() for item in located.evidence})
    size = f"within about {round(located.radius_km * 1000)} metres" if located.radius_km < 1 else \
        f"within about {located.radius_km:g} kilometres"
    lead = {"exact": "Pinned:", "nearby": "Nearby:", "area": "Roughly:"}[located.tier]
    widened = " Only one kind of clue points there, so I've widened it." if located.widened else ""
    return f"{lead} {where or 'here'}, {size}. Going on: {', '.join(kinds)}.{widened}"


def history_line(located: Located) -> str:
    """One line for Geo's notebook: the result only, never the photo."""
    if located.tier == "unknown":
        return f"Located a photo: no place found{f' (loose guess {located.guess})' if located.guess else ''}."
    kinds = ", ".join(sorted({item.kind for item in located.evidence}))
    return (f"Located a photo: {located.place or located.guess} ({located.tier}, ±{located.radius_km:g} km, "
            f"{located.lat}, {located.lon}) from {kinds}; looked by {located.brain or 'the vision model'}.")

"""Immersive view: every monitor becomes a window into one 3D room behind the glass, seen from where your head is.

The webcam finds your face; the main screen's page turns that into an eye position in meters and shares it with the
other screens' pages through here. Each page draws the same room through its own screen's real-world rectangle
(creative/projection.js), so side monitors turned toward you continue the view instead of repeating it. One fullscreen
browser window per monitor, each with a profile of its own: a separate browser process honours its own window
position, so each one lands on its own monitor. The room holds the open Workplace board: build models, pictures, notes.

Sizes are estimates: Windows reports how many pixels a monitor fits per inch only as its scale setting, so a pixel is
taken as 1/96 inch at 100%. Depth is a little off on a screen whose scale doesn't match its real size; the effect still
holds. One viewer at a time: the view is right for one pair of eyes.
"""
from __future__ import annotations

import json
import math
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import app_window

BEZEL_M = 0.012               # the frame between two monitors' pictures
MAX_ANGLE = 60                # how far a side monitor can be turned in toward you
ANGLE_STEP = 5
TRACKING_SECONDS = 3.0        # the main screen's page says where you are many times a second while it's open
MAX_PICTURES, MAX_CARDS, CARD_TEXT = 12, 16, 600
PING_SECONDS = 2.0
POST_LIMIT = 2048
WINDOWS_PPI = 96              # a 100%-scaled Windows pixel
MAC_PPI = 110                 # a macOS point, near enough for current Macs and monitors
DEFAULT_DISPLAY = {"left": 0, "top": 0, "width": 1920, "height": 1080, "ppi": WINDOWS_PPI, "scale": 1.0, "primary": True}

Display = dict[str, Any]
Vec = list[float]


# ---------- the monitors, as the OS has them ----------

def list_displays() -> list[Display]:
    """Every monitor: its rectangle in the OS's desktop coordinates, how many of those units fit an inch, its scale
    and whether it's the main one. Sorted left to right, so a monitor's index is stable while the layout is."""
    try:
        displays = _windows_displays() if sys.platform == "win32" else _mss_displays()
    except Exception:  # noqa: BLE001 - a view on one screen beats no view
        displays = []
    displays = displays or [dict(DEFAULT_DISPLAY)]
    if not any(display["primary"] for display in displays):
        displays[0]["primary"] = True
    return sorted(displays, key=lambda display: (display["left"], display["top"]))


def _mss_displays() -> list[Display]:
    import mss
    ppi = MAC_PPI if sys.platform == "darwin" else WINDOWS_PPI
    with mss.mss() as capture:
        return [{"left": int(m["left"]), "top": int(m["top"]), "width": int(m["width"]), "height": int(m["height"]),
                 "ppi": ppi, "scale": 1.0, "primary": m["left"] == 0 and m["top"] == 0} for m in capture.monitors[1:]]


def _windows_displays() -> list[Display]:
    """Physical pixels (asked as a per-monitor DPI aware thread, whatever the process is) and each monitor's scale."""
    import ctypes
    from ctypes import wintypes
    user32, shcore = ctypes.windll.user32, ctypes.windll.shcore

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    previous = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    found: list[Display] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                       wintypes.LPARAM)

    def collect(monitor, _dc, _rect, _param):
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            dpi_x, dpi_y = wintypes.UINT(96), wintypes.UINT(96)
            shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))  # MDT_EFFECTIVE_DPI
            rect = info.rcMonitor
            found.append({"left": rect.left, "top": rect.top, "width": rect.right - rect.left,
                          "height": rect.bottom - rect.top, "ppi": float(dpi_x.value), "scale": dpi_x.value / 96,
                          "primary": bool(info.dwFlags & 1)})
        return True

    try:
        user32.EnumDisplayMonitors(None, None, callback_type(collect), 0)
    finally:
        if previous:
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(previous))
    return found


# ---------- where the screens are in the room ----------

def _meters(display: Display) -> float:
    return 0.0254 / max(1.0, float(display["ppi"]))


def _stacked(display: Display, primary: Display) -> bool:
    """Above or below the main screen rather than beside it: most of its width sits over the main screen's."""
    overlap = min(display["left"] + display["width"], primary["left"] + primary["width"]) - max(display["left"], primary["left"])
    return overlap > display["width"] / 2


def screen_layout(displays: list[Display], angles: dict[str, float] | None = None) -> list[dict[str, Any]]:
    """Each monitor as a rectangle in meters: pa lower-left, pb lower-right, pc upper-left. The main monitor is
    flat in z = 0 and centred on x = 0; monitors beside it hinge on its edges, each turned in toward you by its angle
    (degrees, keyed by index), and the next one out continues from that turn. Monitors above or below stay flat."""
    angles = angles or {}
    primary_index = next((i for i, display in enumerate(displays) if display["primary"]), 0)
    primary = displays[primary_index]
    unit = _meters(primary)
    half_width = primary["width"] * unit / 2
    top_of_primary = primary["height"] * unit / 2
    center_x = primary["left"] + primary["width"] / 2

    def vertical(display: Display) -> tuple[float, float]:
        top = top_of_primary - (display["top"] - primary["top"]) * unit
        return top - display["height"] * _meters(display), top

    def screen(index: int, pa: Vec, pb: Vec, top: float) -> dict[str, Any]:
        return {"index": index, "primary": index == primary_index, "angle": _angle(angles, index),
                "pa": pa, "pb": pb, "pc": [pa[0], top, pa[2]]}

    bottom, top = vertical(primary)
    placed = {primary_index: screen(primary_index, [-half_width, bottom, 0.0], [half_width, bottom, 0.0], top)}
    for index, display in enumerate(displays):
        if index != primary_index and _stacked(display, primary):
            bottom, top = vertical(display)
            offset = (display["left"] + display["width"] / 2 - center_x) * unit
            width = display["width"] * _meters(display)
            placed[index] = screen(index, [offset - width / 2, bottom, 0.0], [offset + width / 2, bottom, 0.0], top)
    beside = [i for i in range(len(displays)) if i not in placed]
    for side in (1, -1):  # to the right, then to the left, nearest first
        chain = sorted((i for i in beside if (displays[i]["left"] + displays[i]["width"] / 2 > center_x) == (side == 1)),
                       key=lambda i: side * displays[i]["left"])
        edge, heading = [side * half_width, 0.0], 0.0
        for index in chain:
            display = displays[index]
            heading += math.radians(_angle(angles, index))
            step = [side * math.cos(heading), math.sin(heading)]  # turned in: the far edge comes toward you (+z)
            near = [edge[0] + step[0] * BEZEL_M, edge[1] + step[1] * BEZEL_M]
            width = display["width"] * _meters(display)
            far = [near[0] + step[0] * width, near[1] + step[1] * width]
            bottom, top = vertical(display)
            left_end, right_end = (near, far) if side == 1 else (far, near)
            placed[index] = screen(index, [left_end[0], bottom, left_end[1]], [right_end[0], bottom, right_end[1]], top)
            edge = far
    return [placed[i] for i in range(len(displays))]


def _angle(angles: dict[str, float], index: int) -> float:
    try:
        return max(0.0, min(MAX_ANGLE, float(angles.get(str(index), 0))))
    except (TypeError, ValueError):
        return 0.0


def webcam_position(screens: list[dict[str, Any]]) -> Vec:
    """The webcam sits on top of the main screen, in the middle."""
    main = next(screen for screen in screens if screen["primary"])
    return [(main["pa"][0] + main["pb"][0]) / 2, main["pc"][1] + 0.01, 0.0]


def resting_eye(screens: list[dict[str, Any]]) -> Vec:
    """Where the eye is taken to be until a face is found: 60 cm out, a little above the main screen's middle."""
    main = next(screen for screen in screens if screen["primary"])
    return [(main["pa"][0] + main["pb"][0]) / 2, main["pa"][1] + (main["pc"][1] - main["pa"][1]) * 0.6, 0.6]


def window_point(displays: list[Display], index: int) -> tuple[int, int]:
    """A point well inside monitor `index`, in the units the browser's --window-position takes. Windows browsers
    count in scaled pixels laid side by side from the main monitor; a fullscreen window then fills the monitor it
    landed on, so the middle of each monitor leaves plenty of room for rounding."""
    display = displays[index]
    if sys.platform != "win32":
        return display["left"] + display["width"] // 2, display["top"] + display["height"] // 2
    primary = next(d for d in displays if d["primary"])
    scaled_left = 0.0
    if display is not primary:
        side = 1 if display["left"] >= primary["left"] + primary["width"] else -1 if display["left"] < primary["left"] else 0
        between = [d for d in displays if d is not display and d is not primary and
                   (primary["left"] < d["left"] < display["left"] if side == 1 else display["left"] < d["left"] < primary["left"])]
        if side == 1:
            scaled_left = primary["width"] / primary["scale"] + sum(d["width"] / d["scale"] for d in between)
        elif side == -1:
            scaled_left = -sum(d["width"] / d["scale"] for d in [*between, display])
        else:
            scaled_left = (display["left"] - primary["left"]) / display["scale"]
    scaled_top = (display["top"] - primary["top"]) / (display["scale"] if display["top"] >= primary["top"] else primary["scale"])
    return (int(scaled_left + display["width"] / display["scale"] / 2),
            int(scaled_top + display["height"] / display["scale"] / 2))


# ---------- what's in the room ----------

def scene_items(board_items: list[dict[str, Any]], fallback_model: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The Workplace board as things in the room: build models, pictures and sketches, notes as cards. Without a board,
    the last build Nova analysed (if any)."""
    models: list[dict[str, Any]] = []
    pictures: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []
    for item in board_items:
        name = str(item.get("name") or "")
        if item.get("kind") == "model":
            try:
                spec = json.loads(item.get("text") or "")
            except ValueError:
                continue
            if isinstance(spec, dict) and spec.get("parts"):
                models.append({"kind": "model", "id": item["id"], "name": name or str(spec.get("title") or ""), "spec": spec})
        elif item.get("image") and len(pictures) < MAX_PICTURES:
            pictures.append({"kind": "picture", "id": item["id"], "name": name, "image": item["image"]})
        elif str(item.get("text") or "").strip() and len(cards) < MAX_CARDS:
            cards.append({"kind": "card", "id": item["id"], "name": name or ("Nova" if item.get("kind") == "nova" else ""),
                          "text": str(item["text"])[:CARD_TEXT]})
    if not board_items and fallback_model and fallback_model.get("parts"):
        models.append({"kind": "model", "id": "lastbuild", "name": str(fallback_model.get("title") or ""), "spec": fallback_model})
    return [*models, *pictures, *cards]


# ---------- the windows and the eye they share ----------

def profile_root() -> Path:
    import os
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Alfred" / "immersive-browser"


class ImmersiveView:
    """The open immersive windows, the room they show, and the eye position the main screen's page shares."""

    def __init__(self, page_url: Callable[[], str], content: Callable[[], list[dict[str, Any]]],
                 angles: Callable[[], dict[str, float]], save_angles: Callable[[dict[str, float]], None],
                 displays: Callable[[], list[Display]] = list_displays,
                 launch: Callable[[list[str]], Any] = subprocess.Popen) -> None:
        self._page_url, self._content, self._angles, self._save_angles = page_url, content, angles, save_angles
        self._displays_source, self._launch = displays, launch
        self._lock = threading.Lock()
        self._displays: list[Display] = []
        self._processes: list[Any] = []
        self._clients: list[queue.Queue] = []
        self._version = 0
        self._heard_at = 0.0
        self._eye: Vec | None = None

    @property
    def open(self) -> bool:
        return bool(self._processes)

    @property
    def tracking(self) -> bool:
        """The main screen's page is running (and so holds the webcam)."""
        return time.monotonic() - self._heard_at < TRACKING_SECONDS

    def start(self) -> str:
        browser = app_window.find_edge()
        if browser is None:
            return "The immersive view needs Microsoft Edge or Chrome, and neither was found."
        self.stop()
        displays = self._displays_source()
        with self._lock:
            self._displays, self._version = displays, self._version + 1
            self._heard_at = time.monotonic()  # the page takes a few seconds to start; the webcam stays its meanwhile
        base = self._page_url()
        for index, display in enumerate(displays):
            x, y = window_point(displays, index)
            tracker = display["primary"]
            url = f"{base}{'&' if '?' in base else '?'}screen={index}{'&track=1' if tracker else ''}"
            args = [str(browser), "--kiosk", url, "--edge-kiosk-type=fullscreen", f"--user-data-dir={profile_root() / str(index)}",
                    f"--window-position={x},{y}", "--no-first-run", "--no-default-browser-check",
                    "--disable-features=Translate", "--hide-crash-restore-bubble"]
            if tracker:
                args.append("--use-fake-ui-for-media-stream")  # this profile only ever opens this page: no camera prompt
            self._processes.append(self._launch(args))
        count = len(displays)
        return (f"Immersive view is on across {count} screens. Move your head: the room is behind the glass. "
                "Esc or 'exit immersive' closes it; [ and ] on a side screen turn it to match how your monitor is angled."
                if count > 1 else "Immersive view is on. Move your head: the room is behind the glass. Esc closes it.")

    def stop(self) -> str:
        if not self._processes:
            return "The immersive view isn't open."
        self._push({"type": "close"})  # the pages close themselves; whatever is left after a moment is ended
        processes, self._processes = self._processes, []
        self._heard_at = 0.0

        def end() -> None:
            time.sleep(1.5)
            for process in processes:
                try:
                    if process.poll() is None:
                        process.terminate()
                except Exception:  # noqa: BLE001 - already gone
                    pass

        threading.Thread(target=end, name="NovaImmersiveClose", daemon=True).start()
        return "Immersive view closed."

    def refresh(self) -> None:
        """The board changed: the pages fetch the room again."""
        if self.open:
            with self._lock:
                self._version += 1
            self._push({"type": "scene"})

    def scene(self) -> dict[str, Any]:
        with self._lock:
            displays = self._displays or self._displays_source()
            version = self._version
        screens = screen_layout(displays, self._angles())
        return {"version": version, "screens": screens, "webcam": webcam_position(screens), "rest": resting_eye(screens),
                "items": self._content()}

    def set_eye(self, eye: Any) -> None:
        """From the main screen's page: where your eye is (or null: no face right now). Also its heartbeat."""
        self._heard_at = time.monotonic()
        if isinstance(eye, list) and len(eye) == 3 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in eye):
            self._eye = [float(v) for v in eye]
            self._push({"type": "eye", "eye": self._eye})

    def turn(self, index: Any, step: Any) -> None:
        """A side screen's angle, one step at a time from its own page ([ and ])."""
        try:
            index, step = int(index), int(step)
        except (TypeError, ValueError):
            return
        angles = {str(key): float(value) for key, value in (self._angles() or {}).items()}
        angles[str(index)] = max(0.0, min(MAX_ANGLE, angles.get(str(index), 0.0) + (ANGLE_STEP if step > 0 else -ANGLE_STEP)))
        self._save_angles(angles)
        self.refresh()

    # ---------- the pages' stream ----------

    def _push(self, event: dict[str, Any]) -> None:
        with self._lock:
            for client in self._clients:
                try:
                    client.put_nowait(event)
                except queue.Full:
                    pass  # a stalled page catches up from the next eye

    def stream(self, write: Callable[[bytes], None]) -> None:
        client: queue.Queue = queue.Queue(maxsize=64)
        with self._lock:
            self._clients.append(client)
            if self._eye is not None:
                client.put_nowait({"type": "eye", "eye": self._eye})
        try:
            while True:
                try:
                    data = f"data: {json.dumps(client.get(timeout=PING_SECONDS))}\n\n"
                except queue.Empty:
                    data = ": ping\n\n"
                write(data.encode())
        except OSError:
            pass
        finally:
            with self._lock:
                if client in self._clients:
                    self._clients.remove(client)

    # ---------- HTTP, on the creative server ----------

    def handle_get(self, handler: Any, route: str) -> None:
        if not _loopback(handler):
            handler.send_error(403)
            return
        if route == "/immersive/scene":
            _send_json(handler, self.scene())
        elif route == "/immersive/stream":
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream")
            handler.send_header("Cache-Control", "no-store")
            handler.end_headers()

            def write(data: bytes) -> None:
                handler.wfile.write(data)
                handler.wfile.flush()

            self.stream(write)
        else:
            handler.send_error(404)

    def handle_post(self, handler: Any, route: str, raw: bytes | None) -> None:
        """JSON only and from loopback: a web page elsewhere can't send it without a CORS preflight, which is never
        answered, nor reach it through a rebound hostname. The server has already read the body (raw)."""
        if (not _loopback(handler) or handler.headers.get("Content-Type") != "application/json"
                or raw is None or len(raw) > POST_LIMIT):
            handler.send_error(400)
            return
        try:
            data = json.loads(raw)
        except ValueError:
            handler.send_error(400)
            return
        if not isinstance(data, dict):
            handler.send_error(400)
            return
        if route == "/immersive/eye":
            self.set_eye(data.get("eye"))
        elif route == "/immersive/turn":
            self.turn(data.get("screen"), data.get("step"))
        elif route == "/immersive/exit":
            self.stop()
        else:
            handler.send_error(404)
            return
        handler.send_response(204)
        handler.end_headers()


def _loopback(handler: Any) -> bool:
    port = handler.server.server_address[1]
    return handler.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")


def _send_json(handler: Any, body: dict[str, Any]) -> None:
    data = json.dumps(body).encode()
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)

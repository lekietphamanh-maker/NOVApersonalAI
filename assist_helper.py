"""Nova's screen helper process (Windows): UI Automation snapshots, click-through overlays, input.

It runs as its own per-monitor-DPI-aware process, so every rectangle, overlay position and cursor
coordinate is a physical desktop pixel on every monitor. The dashboard talks to it through
screen_assist.ScreenAssist: one JSON request per stdin line, one JSON response per stdout line.
Start it with `python assist_helper.py` or `Nova.exe --screen-assist`.
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import re
import sys
import threading
import time
from functools import partial

TRANSPARENT = "#010203"
CYAN = "#ffb040"  # Nova gold (name kept: used throughout this file)
NOTE_BACKGROUND = "#ffe08a"
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80000, 0x20, 0x80, 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x11
GA_ROOT = 2
PER_MONITOR_AWARE_V2 = -4


def _snapshot(hwnd: int, automation=None, uia=None) -> dict:
    """Every enabled, on-screen control of one window, in one cached UI Automation call."""
    from pywinauto.uia_defines import IUIA
    uia = uia or IUIA()
    automation, ids = automation or uia.iuia, uia.UIA_dll
    cache = automation.CreateCacheRequest()
    for property_id in (ids.UIA_NamePropertyId, ids.UIA_ControlTypePropertyId, ids.UIA_BoundingRectanglePropertyId,
                        ids.UIA_IsEnabledPropertyId, ids.UIA_IsOffscreenPropertyId, ids.UIA_IsPasswordPropertyId):
        cache.AddProperty(property_id)
    window = automation.ElementFromHandle(hwnd)
    found = window.FindAllBuildCache(ids.TreeScope_Descendants, automation.CreateTrueCondition(), cache)
    elements = []
    for index in range(found.Length):
        element = found.GetElement(index)
        # Password fields are left out entirely, so the model can never target one.
        if element.CachedIsOffscreen or not element.CachedIsEnabled or element.CachedIsPassword:
            continue
        rect = element.CachedBoundingRectangle
        elements.append({
            "role": uia.known_control_type_ids.get(element.CachedControlType, ""),
            "name": element.CachedName or "",
            "rect": [rect.left, rect.top, rect.right, rect.bottom],
        })
    return {"window_title": window.CurrentName or "", "elements": elements}


def _text(hwnd: int, automation=None, uia=None, limit: int = 6000) -> dict:  # limit: characters per read
    """The visible static text of one window (problem statements, labels, paragraphs)."""
    from pywinauto.uia_defines import IUIA
    uia = uia or IUIA()
    automation, ids = automation or uia.iuia, uia.UIA_dll
    cache = automation.CreateCacheRequest()
    for property_id in (ids.UIA_NamePropertyId, ids.UIA_IsOffscreenPropertyId):
        cache.AddProperty(property_id)
    is_text = automation.CreatePropertyCondition(ids.UIA_ControlTypePropertyId, ids.UIA_TextControlTypeId)
    window = automation.ElementFromHandle(hwnd)
    found = window.FindAllBuildCache(ids.TreeScope_Descendants, is_text, cache)
    lines: list[str] = []
    for index in range(found.Length):
        element = found.GetElement(index)
        name = " ".join((element.CachedName or "").split())
        if name and not element.CachedIsOffscreen and name not in lines:
            lines.append(name)
            if sum(map(len, lines)) > limit:
                break
    return {"window_title": window.CurrentName or "", "text": "\n".join(lines)[:limit]}


def _glance(hwnd: int) -> dict:
    """A small gray thumbnail of one window, so a walkthrough notices when the user did a step."""
    import base64
    import ctypes.wintypes
    import mss
    from PIL import Image
    rect = ctypes.wintypes.RECT()
    if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ValueError("the window is gone")
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 8 or height < 8:
        raise ValueError("the window is not visible")
    with mss.mss() as screen:  # Nova's overlays are excluded from capture, so they never count as a change
        shot = screen.grab({"left": rect.left, "top": rect.top, "width": width, "height": height})
    image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").convert("L").resize((160, 100), Image.Resampling.BILINEAR)
    return {"glance": base64.b64encode(image.tobytes()).decode(), "rect": [rect.left, rect.top, rect.right, rect.bottom]}


SHOT_LONG_SIDE = 1568  # Claude reads images up to about this size without shrinking them itself
MARK_COLOR = (255, 45, 150)


def _shot(hwnd: int, marks: list) -> dict:
    """A color screenshot of one window with each control's number drawn on it (Set-of-Marks, as in Clicky), as a
    JPEG, so a model that can see matches the picture to the SCREEN list. Nova's overlays aren't in it."""
    import base64
    import ctypes.wintypes
    import io
    import mss
    from PIL import Image, ImageDraw, ImageFont
    rect = ctypes.wintypes.RECT()
    if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ValueError("the window is gone")
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 8 or height < 8:
        raise ValueError("the window is not visible")
    with mss.mss() as screen:
        shot = screen.grab({"left": rect.left, "top": rect.top, "width": width, "height": height})
    image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arialbd.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    for number, (left, top, right, bottom) in marks:
        box = (left - rect.left, top - rect.top, right - rect.left, bottom - rect.top)
        draw.rectangle(box, outline=MARK_COLOR, width=2)
        label = draw.textbbox((box[0] + 3, box[1] + 1), str(number), font=font)
        draw.rectangle((label[0] - 3, label[1] - 1, label[2] + 3, label[3] + 1), fill=MARK_COLOR)
        draw.text((box[0] + 3, box[1] + 1), str(number), fill=(255, 255, 255), font=font)
    scale = min(1.0, SHOT_LONG_SIDE / max(image.size))
    if scale < 1.0:
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return {"image": base64.b64encode(buffer.getvalue()).decode(), "size": list(image.size)}


def _focus(hwnd: int | None) -> None:
    if not hwnd:
        return
    from pywinauto.controls.hwndwrapper import HwndWrapper
    try:
        HwndWrapper(hwnd).set_focus()
    except Exception:
        pass  # The click itself still focuses the control.


class StoppedByUser(Exception):
    """The user pressed Esc while Nova was moving the mouse or typing."""


STOP_KEYS = [0x1B]  # the stop hotkey (SETTINGS → Hotkeys); Esc unless the owner changed it


def _escape_pressed() -> bool:
    """The stop hotkey from the user. Nova's own text never contains it, and a step that presses Esc itself isn't
    checked."""
    held = [bool(ctypes.windll.user32.GetAsyncKeyState(key) & 0x8001) for key in STOP_KEYS]
    return bool(held) and all(held)


def _glide_and_click(hwnd: int, x: int, y: int, button: str = "left") -> None:
    """Move the real cursor visibly so the user can follow, then click (left, right or double). Esc stops it before the click."""
    import ctypes.wintypes
    from pywinauto import mouse
    _escape_pressed()  # clears an old "was pressed" note, so only a fresh Esc counts
    _focus(hwnd)
    start = ctypes.wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(start))
    for step in range(1, 15):
        progress = step / 14
        eased = progress * progress * (3 - 2 * progress)
        ctypes.windll.user32.SetCursorPos(int(start.x + (x - start.x) * eased), int(start.y + (y - start.y) * eased))
        time.sleep(0.016)
        if _escape_pressed():
            raise StoppedByUser("the user pressed Esc; nothing was clicked")
    if button == "double":
        mouse.double_click(coords=(x, y))
    else:
        mouse.click(button=button, coords=(x, y))


def _scroll(hwnd: int, x: int | None, y: int | None, clicks: int) -> None:
    """The mouse wheel over a point (the window's middle when none is given); clicks > 0 scrolls up."""
    import ctypes.wintypes
    from pywinauto import mouse
    _focus(hwnd)
    if x is None or y is None:
        rect = ctypes.wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise ValueError("the window is gone")
        x, y = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
    ctypes.windll.user32.SetCursorPos(int(x), int(y))
    mouse.scroll(coords=(int(x), int(y)), wheel_dist=int(clicks))


# Addresses Start > Run would open but Nova never does: protocol handlers that have run code from a link (ms-msdt,
# search-ms, ms-appinstaller ...) and programs on other computers (\\server\share). Web pages, mail and Settings are fine.
_OPENABLE_SCHEMES = ("http", "https", "mailto", "ms-settings")


def open_refusal(target: str) -> str:
    """Why the helper won't open target ('' when it will)."""
    target = target.strip()
    if not target or len(target) > 300 or any(ord(character) < 32 for character in target):
        return "that is not something Windows can open"
    if target.startswith(("\\\\", "//")):
        return "Nova doesn't open programs or files on other computers"
    scheme = re.match(r"([a-z][a-z0-9+.-]*):", target, re.IGNORECASE)
    if scheme and len(scheme.group(1)) > 1 and scheme.group(1).lower() not in _OPENABLE_SCHEMES:
        return f"Nova doesn't open {scheme.group(1)}: links"
    return ""


def _open(target: str) -> None:
    """Open a program, a web address, a file or a folder the way Start > Run would."""
    refusal = open_refusal(target)
    if refusal:
        raise ValueError(refusal)
    if ctypes.windll.shell32.ShellExecuteW(None, "open", target.strip(), None, None, 1) <= 32:
        raise ValueError(f"Windows could not open {target.strip()[:80]}")


def _type(hwnd: int, x: int, y: int, text: str) -> dict:
    _glide_and_click(hwnd, x, y)
    return _send_text(text)


def _send_text(text: str) -> dict:
    """Type into the focused control a few characters at a time (Esc stops it), then read its value back."""
    from pywinauto import keyboard
    from pywinauto.uia_defines import IUIA
    time.sleep(0.15)
    keys = ["{%s}" % character if character in "+^%~(){}[]" else character for character in text]
    stopped = False
    for start in range(0, len(keys), 6):  # a few characters at a time, so Esc can stop a long answer halfway
        if _escape_pressed():
            stopped = True
            break
        keyboard.send_keys("".join(keys[start:start + 6]), pause=0.01, with_spaces=True, with_tabs=True,
                           with_newlines=True)
    time.sleep(0.2)
    uia = IUIA()
    value = uia.iuia.GetFocusedElement().GetCurrentPropertyValue(uia.UIA_dll.UIA_ValueValuePropertyId)
    return {"value": value if isinstance(value, str) else None, "stopped": stopped}


# ---------- Acting without the mouse: UI Automation patterns (the Cua way) ----------

QUIET_WAIT_SECONDS = 3.0  # a pattern call can block until a dialog it opened closes; past this the press counts as done
PRESS_PATTERNS = ("Invoke", "Toggle", "SelectionItem", "ExpandCollapse")  # a left click, tried in this order
BROWSER_WINDOW_CLASSES = {"Chrome_WidgetWin_1", "MozillaWindowClass"}  # pages there may ignore a value set by UIA
VALUE_ROLES = {"edit", "combobox"}
STILL_BUSY = "busy"


def typing_route(role: str, writable: bool, current_value: object, in_browser: bool) -> str:
    """"SetValue" puts the text into an empty native field at once; "keys" focuses the control through UI Automation
    and types, so the text lands at the caret as a person's would."""
    if role.casefold() in VALUE_ROLES and writable and current_value == "" and not in_browser:
        return "SetValue"
    return "keys"


def _plain_name(name: object) -> str:
    return " ".join(str(name or "").split())[:60]  # as screen_elements numbers it


def _find_control(automation, uia, hwnd: int, element: dict):
    """The control the model picked (role, name and rectangle from the newest snapshot), or None."""
    ids = uia.UIA_dll
    cache = automation.CreateCacheRequest()
    for property_id in (ids.UIA_NamePropertyId, ids.UIA_ControlTypePropertyId, ids.UIA_BoundingRectanglePropertyId,
                        ids.UIA_IsPasswordPropertyId):
        cache.AddProperty(property_id)
    found = automation.ElementFromHandle(hwnd).FindAllBuildCache(ids.TreeScope_Descendants,
                                                                 automation.CreateTrueCondition(), cache)
    role, name, rect = str(element["role"]).casefold(), _plain_name(element["name"]), [int(v) for v in element["rect"]]
    for index in range(found.Length):
        control = found.GetElement(index)
        bounds = control.CachedBoundingRectangle
        if (not control.CachedIsPassword and [bounds.left, bounds.top, bounds.right, bounds.bottom] == rect
                and uia.known_control_type_ids.get(control.CachedControlType, "").casefold() == role
                and _plain_name(control.CachedName) == name):
            return control
    return None


def _new_client(uia):
    """A UI Automation client of this thread's own (the shared one belongs to the main thread)."""
    import comtypes
    return comtypes.CoCreateInstance(uia.ui_automation_client.CUIAutomation._reg_clsid_,
                                     interface=uia.ui_automation_client.IUIAutomation,
                                     clsctx=comtypes.CLSCTX_INPROC_SERVER)


# A window whose press is still running (it opened a dialog that waits for the owner) doesn't answer UI Automation
# until the dialog closes: looking at it again would hang. Such windows are read with a time limit, through the dialog.
HELD_LOOK_SECONDS = 3.0
_held: dict[int, threading.Thread] = {}  # GUI thread id -> the press still running on it


def _window_thread(hwnd: int) -> int:
    return ctypes.windll.user32.GetWindowThreadProcessId(hwnd, None)


def _is_held(hwnd: int) -> bool:
    if not _held:
        return False
    thread = _window_thread(hwnd)
    worker = _held.get(thread)
    if worker is not None and not worker.is_alive():
        del _held[thread]  # the dialog was answered: the window answers again
        return False
    return worker is not None


WIN32_ROLES = {"button": "Button", "static": "Text", "edit": "Edit"}
SENT_TEXT_MS = 500  # a box's thread answers window messages from its own message loop; a hung one is skipped


def _sent_text(hwnd: int) -> str:
    """A control's text through WM_GETTEXT, which Windows carries across processes, with a time limit."""
    import ctypes.wintypes
    user32, result = ctypes.windll.user32, ctypes.wintypes.DWORD()
    buffer = ctypes.create_unicode_buffer(1024)
    if not user32.SendMessageTimeoutW(hwnd, 0x000D, 1024, buffer, 0x0002, SENT_TEXT_MS, ctypes.byref(result)):
        return ""  # WM_GETTEXT, SMTO_ABORTIFHUNG
    return " ".join(buffer.value.split())


def _win32_box(dialog: int) -> dict | None:
    """A plain Windows dialog (a message box, a save prompt) read with window messages instead of UI Automation, which
    can't reach it while the press that opened it is still running. None when it has no such controls."""
    import ctypes.wintypes
    user32 = ctypes.windll.user32
    controls: list[int] = []
    gather = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)(
        lambda child, _param: controls.append(child) or True)
    user32.EnumChildWindows(dialog, gather, 0)
    elements, said = [], []
    for child in controls:
        if not user32.IsWindowVisible(child):
            continue
        kind = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(child, kind, 64)
        role, name = WIN32_ROLES.get(kind.value.casefold()), _sent_text(child)
        if role is None or (not name and role != "Edit"):
            continue
        if role == "Text":
            said.append(name)
            continue
        rect = ctypes.wintypes.RECT()
        user32.GetWindowRect(child, ctypes.byref(rect))
        if user32.IsWindowEnabled(child):
            elements.append({"role": role, "name": name.replace("&", ""), "rect": [rect.left, rect.top, rect.right, rect.bottom]})
    if not elements and not said:
        return None
    title = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(dialog, title, 256)
    return {"window_title": title.value + (f' (it says: "{" ".join(said)}")' if said else ""), "elements": elements,
            "text": "\n".join(said)}


def _look_at_held(hwnd: int, read) -> dict:
    """What the dialog the held window opened shows: through window messages when it is a plain Windows dialog, else
    read(window, automation, uia) from a thread of its own, within HELD_LOOK_SECONDS. TimeoutError when even the dialog
    doesn't answer."""
    import comtypes
    from pywinauto.uia_defines import IUIA
    dialog = ctypes.windll.user32.GetLastActivePopup(hwnd)  # the box it opened, or the window itself
    if dialog and dialog != hwnd:
        box = _win32_box(dialog)
        if box is not None:
            return {"window_title": box["window_title"], "elements": box["elements"]} if read is _snapshot else \
                {"window_title": box["window_title"], "text": box["text"]}
    uia = IUIA()
    outcome: dict = {}

    def work() -> None:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        try:
            outcome["result"] = read(dialog or hwnd, _new_client(uia), uia)
        except Exception as exc:  # handed to the request, which answers with it
            outcome["error"] = exc
        finally:
            comtypes.CoUninitialize()

    worker = threading.Thread(target=work, name="NovaHeldLook", daemon=True)
    worker.start()
    worker.join(HELD_LOOK_SECONDS)
    if worker.is_alive():
        raise TimeoutError("the app is waiting for a dialog it opened and doesn't answer until the owner closes it")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["result"]


def _with_control(hwnd: int, element: dict, action):
    """action(control, uia) on the picked control, from a thread with its own UI Automation client: a pattern call
    that opens a dialog can block until the dialog closes. None when the control isn't found; STILL_BUSY when the call
    had started but not returned after QUIET_WAIT_SECONDS. A search still running then is abandoned (None), and the lock
    keeps it from acting afterwards, so the mouse fallback can never press or type a second time."""
    import comtypes
    from pywinauto.uia_defines import IUIA
    uia = IUIA()
    outcome: dict = {}
    deciding = threading.Lock()

    def work() -> None:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        try:
            control = _find_control(_new_client(uia), uia, hwnd, element)
            with deciding:
                if control is None or outcome.get("abandoned"):
                    return
                outcome["started"] = True
            outcome["result"] = action(control, uia)
        except Exception as exc:  # handed to the request, which answers with it
            outcome["error"] = exc
        finally:
            comtypes.CoUninitialize()

    worker = threading.Thread(target=work, name="NovaQuietHands", daemon=True)
    worker.start()
    worker.join(QUIET_WAIT_SECONDS)
    with deciding:
        if worker.is_alive() and not outcome.get("started"):
            outcome["abandoned"] = True
            return None
    if worker.is_alive():
        _held[_window_thread(hwnd)] = worker
        return STILL_BUSY
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("result")


def _press_by_pattern(control, _uia: object) -> str | None:
    """The first pattern that does what a left click would; None when the control has none of them."""
    from pywinauto.uia_defines import NoPatternInterfaceError, get_elem_interface
    for pattern in PRESS_PATTERNS:
        try:
            interface = get_elem_interface(control, pattern)
        except NoPatternInterfaceError:
            continue
        if pattern == "Invoke":
            interface.Invoke()
        elif pattern == "Toggle":
            interface.Toggle()
        elif pattern == "SelectionItem":
            interface.Select()
        elif interface.CurrentExpandCollapseState == 0:  # collapsed
            interface.Expand()
        else:
            interface.Collapse()
        return pattern
    return None


def _quiet_click(hwnd: int, element: dict, x: int, y: int, button: str) -> dict:
    """A left click through UI Automation, so the owner keeps the mouse; the glide-click when that can't be done."""
    import comtypes
    if _is_held(hwnd):  # UI Automation can't reach it until its box closes: the box's buttons get a real click
        _glide_and_click(ctypes.windll.user32.GetLastActivePopup(hwnd) or hwnd, x, y, button)
        return {"how": "mouse"}
    try:
        how = _with_control(hwnd, element, _press_by_pattern) if button == "left" else None
    except comtypes.COMError:
        how = None  # the pattern refused (a disabled or vanished control): the mouse tries the real thing
    if how == STILL_BUSY:
        return {"how": "Invoke"}  # still running: it opened a window that waits for the owner
    if how is None:
        _glide_and_click(hwnd, x, y, button)
        return {"how": "mouse"}
    return {"how": how}


def _prepare_typing(control, uia, text: str, in_browser: bool) -> dict:
    import comtypes
    from pywinauto.uia_defines import NoPatternInterfaceError, get_elem_interface
    role = uia.known_control_type_ids.get(control.CachedControlType, "")
    try:
        value = get_elem_interface(control, "Value")
        writable, current = not value.CurrentIsReadOnly, value.CurrentValue
    except NoPatternInterfaceError:
        value, writable, current = None, False, None
    if typing_route(role, writable, current, in_browser) == "SetValue":
        value.SetValue(text)
        try:
            after = value.CurrentValue
        except comtypes.COMError:
            after = None  # set, but it can't be read back
        return {"value": after if isinstance(after, str) else None, "stopped": False, "how": "SetValue"}
    control.SetFocus()
    return {"how": "keys"}


def _quiet_type(hwnd: int, element: dict, x: int, y: int, text: str) -> dict:
    """Type without the mouse: SetValue into an empty native field, else focus the control through UI Automation and
    send the keys; the glide-click and typing when the control can't be found or refuses focus."""
    import comtypes
    window_class = ctypes.create_unicode_buffer(64)
    ctypes.windll.user32.GetClassNameW(hwnd, window_class, 64)
    in_browser = window_class.value in BROWSER_WINDOW_CLASSES
    if _is_held(hwnd):  # a field in the box it opened: UI Automation can't reach it, the mouse and keys can
        return {**_type(ctypes.windll.user32.GetLastActivePopup(hwnd) or hwnd, x, y, text), "how": "mouse"}
    _focus(hwnd)  # the window first, so the control's own focus (and the keys) land in it
    try:
        prepared = _with_control(hwnd, element, lambda control, uia: _prepare_typing(control, uia, text, in_browser))
    except comtypes.COMError:
        prepared = None
    if prepared == STILL_BUSY:  # never type a second time over a SetValue that may still land
        return {"value": None, "stopped": False, "how": "SetValue"}
    if prepared is None:
        return {**_type(hwnd, x, y, text), "how": "mouse"}
    if prepared["how"] == "SetValue":
        return prepared
    _escape_pressed()  # clears an old "was pressed" note, so only a fresh Esc counts
    return {**_send_text(text), "how": "keys"}


def _keys(hwnd: int | None, spec: str) -> None:
    from pywinauto import keyboard
    if "{ESC}" not in spec and _escape_pressed():
        raise StoppedByUser("the user pressed Esc; no keys were pressed")
    _focus(hwnd)
    keyboard.send_keys(spec, pause=0.02)


def _belongs_to_this_process(hwnd: int) -> bool:
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return bool(hwnd) and pid.value == os.getpid()


class Overlays:
    """Topmost, click-through, never-activated windows that only draw."""

    def __init__(self, root) -> None:
        self.root = root
        self.windows: list = []

    def _show(self, geometry: str, build):
        import tkinter as tk
        user32 = ctypes.windll.user32
        owners_window = user32.GetForegroundWindow()
        window = tk.Toplevel(self.root, bg=TRANSPARENT)
        window.overrideredirect(True)
        window.attributes("-topmost", True, "-transparentcolor", TRANSPARENT, "-alpha", 0.96)
        build(window)
        window.geometry(geometry)
        window.update_idletasks()
        hwnd = user32.GetAncestor(window.winfo_id(), GA_ROOT)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                              | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        # Keeps overlays out of Nova's own screenshots (Windows 10 2004+; ignored elsewhere).
        user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        # Tk shows the window before it can be styled, and Windows may activate it (or Tk's root) in that moment.
        if owners_window and _belongs_to_this_process(user32.GetForegroundWindow()):
            user32.SetForegroundWindow(owners_window)
        self.windows.append(window)
        return window

    def _expire(self, window, seconds: float | None) -> None:
        if seconds:
            self.root.after(int(seconds * 1000), lambda: self._close(window))

    def _close(self, window) -> None:
        if window in self.windows:
            self.windows.remove(window)
            window.destroy()

    def highlight(self, rect: list[int], label: str, seconds: float | None, style: str = "box") -> None:
        if style == "arrow":
            return self._arrow(rect, label, seconds)
        import tkinter as tk
        left, top, right, bottom = (int(value) for value in rect)
        pad, strip = 4, 22
        if style == "ring":
            # A circle around the target: grow the box to a square around its center.
            center_x, center_y = (left + right) // 2, (top + bottom) // 2
            radius = max(right - left, bottom - top) // 2 + 10
            left, top, right, bottom = center_x - radius, center_y - radius, center_x + radius, center_y + radius
        width, height = right - left + 2 * pad, bottom - top + 2 * pad + strip

        def build(window) -> None:
            canvas = tk.Canvas(window, bg=TRANSPARENT, highlightthickness=0, width=width, height=height)
            canvas.pack()
            if style == "ring":
                canvas.create_oval(3, strip + 3, width - 3, height - 3, outline=CYAN, width=4)
            else:
                canvas.create_rectangle(2, strip + 2, width - 2, height - 2, outline=CYAN, width=3)
            if label:
                # shortcut: a label wider than the target is clipped; fine for 2-4 word labels.
                text = canvas.create_text(8, strip // 2, text=label[:60], anchor="w", fill="#04121a",
                                          font=("Segoe UI", 9, "bold"))
                x1, y1, x2, y2 = canvas.bbox(text)
                canvas.create_rectangle(x1 - 5, y1 - 2, x2 + 5, y2 + 2, fill=CYAN, outline=CYAN)
                canvas.tag_raise(text)

        self._expire(self._show(f"{width}x{height}+{left - pad}+{top - pad - strip}", build), seconds)

    def _arrow(self, rect: list[int], label: str, seconds: float | None) -> None:
        """A thick arrow coming from the left, tip touching the target's left edge."""
        import tkinter as tk
        left, top, _right, bottom = (int(value) for value in rect)
        width, height = 170, 56
        tip_y = height // 2

        def build(window) -> None:
            canvas = tk.Canvas(window, bg=TRANSPARENT, highlightthickness=0, width=width, height=height)
            canvas.pack()
            canvas.create_line(8, tip_y, width - 6, tip_y, fill=CYAN, width=6, arrow="last", arrowshape=(18, 22, 8))
            if label:
                canvas.create_text(10, 10, text=label[:24], anchor="w", fill=CYAN, font=("Segoe UI", 9, "bold"))

        # shortcut: always drawn on the left; a target at the far left of a monitor gets a clipped arrow.
        self._expire(self._show(f"{width}x{height}+{left - width}+{(top + bottom) // 2 - tip_y}", build), seconds)

    def note(self, rect: list[int], text: str, seconds: float | None) -> None:
        import tkinter as tk
        left, top, right, _bottom = (int(value) for value in rect)

        def build(window) -> None:
            tk.Label(window, text=text[:300], bg=NOTE_BACKGROUND, fg="#1d1d1f", font=("Segoe UI", 10),
                     wraplength=260, justify="left", padx=10, pady=8).pack()

        # shortcut: placed right of the target without clamping to the monitor edge.
        self._expire(self._show(f"+{right + 10}+{top}", build), seconds)

    def clear(self) -> None:
        for window in list(self.windows):
            self._close(window)


def _handle(request: dict, overlays: Overlays) -> dict:
    global STOP_KEYS
    STOP_KEYS = [int(key) for key in request.get("stop_keys") or STOP_KEYS]  # Nova sends the owner's stop hotkey
    command = request.get("cmd")
    if command in ("snapshot", "text"):
        hwnd = int(request["hwnd"])
        read = _snapshot if command == "snapshot" else partial(_text, limit=int(request.get("limit") or 6000))
        return _look_at_held(hwnd, read) if _is_held(hwnd) else read(hwnd)
    if command == "glance":
        return _glance(int(request["hwnd"]))
    if command == "shot":
        return _shot(int(request["hwnd"]), request.get("marks") or [])
    if command == "highlight":
        overlays.highlight(request["rect"], str(request.get("label", "")), request.get("seconds"), str(request.get("style", "box")))
    elif command == "note":
        overlays.note(request["rect"], str(request["text"]), request.get("seconds"))
    elif command == "clear":
        overlays.clear()
    elif command == "click":
        hwnd, x, y, button = int(request["hwnd"]), int(request["x"]), int(request["y"]), str(request.get("button", "left"))
        if request.get("quiet"):
            return _quiet_click(hwnd, request["element"], x, y, button)
        _glide_and_click(hwnd, x, y, button)
    elif command == "scroll":
        _scroll(int(request["hwnd"]), request.get("x"), request.get("y"), int(request["clicks"]))
    elif command == "open":
        _open(str(request["target"]))
    elif command == "type":
        hwnd, x, y, text = int(request["hwnd"]), int(request["x"]), int(request["y"]), str(request["text"])
        return _quiet_type(hwnd, request["element"], x, y, text) if request.get("quiet") else _type(hwnd, x, y, text)
    elif command == "keys":
        _keys(request.get("hwnd"), str(request["keys"]))
    else:
        raise ValueError(f"unknown command {command!r}")
    return {}


def serve() -> int:
    # Must run before any window or UI Automation call so all coordinates are physical pixels.
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(PER_MONITOR_AWARE_V2))
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    overlays = Overlays(root)
    requests: queue.Queue[str | None] = queue.Queue()

    def read_requests() -> None:
        for line in sys.stdin:
            requests.put(line)
        requests.put(None)  # The dashboard closed the pipe: exit.

    def pump() -> None:
        while True:
            try:
                line = requests.get_nowait()
            except queue.Empty:
                break
            if line is None:
                root.destroy()
                return
            if not line.strip():
                continue
            try:
                response = {"ok": True, **_handle(json.loads(line), overlays)}
            except Exception as exc:
                response = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            # ASCII-only JSON, so the pipe's code page never matters.
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
        root.after(15, pump)

    threading.Thread(target=read_requests, name="AlfredAssistStdin", daemon=True).start()
    root.after(15, pump)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())

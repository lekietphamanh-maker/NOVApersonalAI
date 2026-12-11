"""Highlighted text to the second brain: press the keep-hotkey with text selected, and Nova copies it with Ctrl+C,
reads it from the clipboard and puts the owner's own clipboard text back. Everything that touches Windows comes in as
a function, so the logic is tested anywhere."""
from __future__ import annotations

import ctypes
import time
from typing import Callable

MAX_SELECTION = 20_000  # characters kept from one highlight


def grab_selection(copy: Callable[[], None], sequence: Callable[[], int], read: Callable[[], str | None],
                   write: Callable[[str], None], wait: float = 1.0, sleep: Callable[[float], None] = time.sleep) -> str:
    """The text highlighted in the app in front, or "" when nothing was highlighted.

    `sequence` is the clipboard's change counter: a Ctrl+C that copied nothing leaves it alone, which tells "nothing
    selected" apart from "selected the same text that is already on the clipboard"."""
    before_text, before = read(), sequence()
    copy()
    waited = 0.0
    while sequence() == before and waited < wait:
        sleep(0.05)
        waited += 0.05
    if sequence() == before:
        return ""
    copied = read() or ""
    if before_text is not None:
        write(before_text)  # the owner's clipboard is theirs: put it back
    return copied.strip()[:MAX_SELECTION]


PASTE_SETTLE_SECONDS = 0.3  # the app reads the clipboard after Ctrl+V arrives: putting the owner's text back sooner
#                             would paste theirs instead of the dictation


def paste_text(text: str, read: Callable[[], str | None], write: Callable[[str], None], sequence: Callable[[], int],
               paste: Callable[[], None], sleep: Callable[[float], None] = time.sleep) -> bool:
    """Dictation, fast (Handy's and OpenWhispr's way): put the text on the clipboard, press paste, put the owner's
    clipboard text back. Returns False, having touched nothing, when the clipboard holds no text (a picture, files, or
    empty): only text can be put back, so the caller types instead. Rich text comes back as plain text."""
    before = read()
    if not before:
        return False
    write(text)
    ours = sequence()
    paste()
    sleep(PASTE_SETTLE_SECONDS)
    if sequence() == ours:  # something else copied in the meantime: that is newer than the owner's old text, keep it
        write(before)
    return True


# ---------- Windows ----------

CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002
VK_CONTROL, VK_C, VK_V, KEYEVENTF_KEYUP = 0x11, 0x43, 0x56, 0x0002


def _user32():
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes, user32.OpenClipboard.restype = [wintypes.HWND], wintypes.BOOL
    user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
    user32.SetClipboardData.argtypes, user32.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE
    user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    kernel32.GlobalAlloc.argtypes, kernel32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [wintypes.HGLOBAL], ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    return user32, kernel32


def _open_clipboard(user32) -> bool:
    for _attempt in range(25):  # another program may hold the clipboard for a moment
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def clipboard_sequence() -> int:
    return int(_user32()[0].GetClipboardSequenceNumber())


def read_clipboard_text() -> str | None:
    """The clipboard's text, or None when it holds something else (a picture, files) or can't be opened."""
    user32, kernel32 = _user32()
    if not _open_clipboard(user32):
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write_clipboard_text(text: str) -> None:
    user32, kernel32 = _user32()
    if not _open_clipboard(user32):
        return
    try:
        user32.EmptyClipboard()
        data = (text + "\0").encode("utf-16-le")
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        pointer = kernel32.GlobalLock(handle)
        ctypes.memmove(pointer, data, len(data))
        kernel32.GlobalUnlock(handle)
        user32.SetClipboardData(CF_UNICODETEXT, handle)  # the clipboard owns the memory now
    finally:
        user32.CloseClipboard()


def _press_with_ctrl(virtual_key: int) -> None:
    user32 = ctypes.windll.user32
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(virtual_key, 0, 0, 0)
    user32.keybd_event(virtual_key, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def grab_windows_selection() -> str:
    return grab_selection(lambda: _press_with_ctrl(VK_C), clipboard_sequence, read_clipboard_text, write_clipboard_text)


def paste_into_windows(text: str) -> bool:
    return paste_text(text, read_clipboard_text, write_clipboard_text, clipboard_sequence,
                      lambda: _press_with_ctrl(VK_V))

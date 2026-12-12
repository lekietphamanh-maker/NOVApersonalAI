"""End to end on a real Windows desktop: snapshot, highlight, type with read-back, click through an overlay.

Set ALFRED_ASSIST_COMMAND to a JSON list (for example ["dist/Nova/Nova.exe", "--screen-assist"])
to test a packaged helper instead of the source one.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from screen_assist import ScreenAssist, ScreenSession


def cursor_position() -> tuple[int, int]:
    import ctypes
    import ctypes.wintypes
    point = ctypes.wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


FIXTURE_WINDOW_SECONDS = 60


def wait_for_file(path: Path) -> None:
    for _attempt in range(50):
        if path.exists():
            return
        time.sleep(0.1)


@unittest.skipUnless(sys.platform == "win32", "needs a Windows desktop")
class ScreenAssistOnWindowsTests(unittest.TestCase):
    def open_fixture(self, saved: Path) -> int:
        """The test form's window handle, closed when the test ends; if it never shows, why PowerShell didn't open it."""
        import ctypes
        fixture = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                    str(Path(__file__).with_name("fixture_form.ps1")), "-OutFile", str(saved)],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(fixture.kill)
        # A cold PowerShell loading WinForms on a busy CI runner has taken over 20 s.
        deadline = time.monotonic() + FIXTURE_WINDOW_SECONDS
        while time.monotonic() < deadline:
            hwnd = ctypes.windll.user32.FindWindowW(None, "Nova Test Fixture")
            if hwnd:
                time.sleep(0.5)
                return hwnd
            if fixture.poll() is not None:
                break
            time.sleep(0.2)
        ended = fixture.poll()
        printed = fixture.communicate(timeout=5)[0] if ended is not None else f"(still running, no window after {FIXTURE_WINDOW_SECONDS} s)"
        self.fail(f"fixture window never appeared; PowerShell exit code {ended}: {printed}")

    def test_observe_point_type_and_click(self) -> None:
        import ctypes
        user32 = ctypes.windll.user32
        saved = Path(tempfile.mkdtemp()) / "saved.txt"
        hwnd = self.open_fixture(saved)
        command = json.loads(os.environ["ALFRED_ASSIST_COMMAND"]) if os.environ.get("ALFRED_ASSIST_COMMAND") else None
        assist = ScreenAssist(command)
        try:
            session = ScreenSession(assist, lambda: hwnd, threading.Event())
            listing = session.observe()
            print(listing)
            save = next(item for item in session.context.elements if item.role == "button" and item.name == "Save")
            field = next(item for item in session.context.elements if item.role == "edit")

            foreground = user32.GetForegroundWindow()
            self.assertIn("Pointed at", session.point_at(save, "Save"))
            time.sleep(0.5)
            self.assertEqual(user32.GetForegroundWindow(), foreground, "an overlay took focus")

            self.assertIn("Pointed at", session.point_at(field, "Type here", "arrow"))
            self.assertIn("Pointed at", session.point_at(save, "", "ring"))
            text = session.read_text()
            print(text)
            self.assertIn("Question 1: What is 6 times 7?", text)
            self.assertEqual(text.count("Question 1"), 1)  # paging down found nothing new: read once

            self.assertIn("Scrolled down 1", session.scroll(None, "down", 1))  # the wheel over the window's middle
            self.assertIn("Scrolled up 1", session.scroll(field, "up", 1))
            import base64
            picture = session.screenshot()  # what Claude sees: the window with every control's number drawn on it
            self.assertTrue(picture and base64.b64decode(picture)[:2] == b"\xff\xd8", "no JPEG screenshot")
            refused = session.open_target("nova-no-such-program-xyz")  # the helper's "open" answers, and says no
            print(refused.split("\n\n")[0])
            self.assertTrue(refused.startswith("Not done:"), refused)

            # Autopilot acts through UI Automation: SetValue into the empty field, Invoke on Save, and the owner's
            # mouse never moves.
            cursor = cursor_position()
            typed = session.type_text(field, "hello alfred")
            print(typed)
            self.assertIn("now contains: 'hello alfred'", typed)
            clicked = session.click(session.element(save.element_id))
            print(clicked.split("\n\n")[0])
            wait_for_file(saved)
            self.assertEqual(saved.read_text(encoding="utf-8-sig"), "hello alfred")
            self.assertEqual(cursor_position(), cursor, "quiet hands moved the mouse")

            # "Show me": the real cursor glides to Save and clicks through the 12-second highlight that covers it.
            saved.unlink()
            watched = ScreenSession(assist, lambda: hwnd, threading.Event(), show_moves=True)
            watched.observe()
            shown = next(item for item in watched.context.elements if item.role == "button" and item.name == "Save")
            watched.click(shown)
            wait_for_file(saved)
            self.assertEqual(cursor_position(), shown.center)

            # The takeover banner promises that Esc stops Nova: a long answer stops part of the way through.
            def press_escape() -> None:
                time.sleep(0.8)
                user32.keybd_event(0x1B, 0, 0, 0)
                time.sleep(0.05)
                user32.keybd_event(0x1B, 0, 2, 0)  # KEYEVENTF_KEYUP
            threading.Thread(target=press_escape, daemon=True).start()
            started = time.monotonic()
            stopped = session.type_text(field, "x" * 600)
            print(stopped.split("\n\n")[0], f"({time.monotonic() - started:.1f} s)")
            self.assertIn("Stopped: the user pressed Esc", stopped)

            # A press that opens a modal box blocks UI Automation's Invoke until the box closes: Nova moves on.
            session.observe()
            ask = next(item for item in session.context.elements if item.role == "button" and item.name == "Ask")
            started = time.monotonic()
            plain_request = assist.request

            def timed_request(message: dict, *args, **kwargs) -> dict:  # where the time goes, in the CI log
                began = time.monotonic()
                try:
                    return plain_request(message, *args, **kwargs)
                finally:
                    print(f"  helper {message.get('cmd')}: {time.monotonic() - began:.1f} s")
            assist.request = timed_request
            try:
                asked = session.click(ask)
            finally:
                assist.request = plain_request
            print(asked.split("\n\n")[0], f"({time.monotonic() - started:.1f} s)")
            print("  then saw:", asked.split("\n\n", 1)[-1][:300])  # the box it opened, read through the held window
            self.assertTrue(asked.startswith("Clicked"), asked)
            self.assertLess(time.monotonic() - started, 10)
            self.assertTrue(user32.FindWindowW(None, "Nova Test Question"), "the modal box never opened")
            # The box itself is read (its question and its button), and answering it frees the window again.
            self.assertIn('Keep it?', asked)
            ok = next(item for item in session.context.elements if item.role == "button" and item.name == "OK")
            print(session.click(ok).split("\n\n")[0])
            for _attempt in range(30):
                if not user32.FindWindowW(None, "Nova Test Question"):
                    break
                time.sleep(0.2)
            self.assertFalse(user32.FindWindowW(None, "Nova Test Question"), "OK didn't close the box")
            self.assertIn('button "Ask"', session.observe())  # the form answers UI Automation again
        finally:
            assist.close()

    def test_walkthrough_follows_the_user(self) -> None:
        import base64
        from walkthrough import Walkthrough
        saved = Path(tempfile.mkdtemp()) / "saved.txt"
        hwnd = self.open_fixture(saved)
        command = json.loads(os.environ["ALFRED_ASSIST_COMMAND"]) if os.environ.get("ALFRED_ASSIST_COMMAND") else None
        assist = ScreenAssist(command)
        updates: list[tuple] = []
        changed = threading.Condition()

        def on_update(index, status, pointed):
            with changed:
                updates.append((index, status, pointed))
                changed.notify_all()

        def wait_for(count: int) -> None:
            with changed:
                self.assertTrue(changed.wait_for(lambda: len(updates) >= count, timeout=30), updates)
        try:
            glance = assist.request({"cmd": "glance", "hwnd": hwnd})
            self.assertEqual(len(base64.b64decode(glance["glance"])), 160 * 100)

            guide = Walkthrough(assist, hwnd, ['Type a message in "Message"', 'Click "Save"'], on_update)
            guide.start()
            wait_for(1)
            self.assertEqual(updates[0], (0, "step", "Message"))
            # The user types: the walkthrough must notice and move on to Save by itself.
            session = ScreenSession(assist, lambda: hwnd, threading.Event())
            session.observe()
            field = next(item for item in session.context.elements if item.role == "edit")
            session.type_text(field, "hello alfred, this is the walkthrough test")
            wait_for(2)
            print("walkthrough:", updates)
            self.assertEqual(updates[1], (1, "step", "Save"))
            guide.next()  # the user presses Next in the HUD
            wait_for(3)
            self.assertEqual(updates[2], (2, "done", ""))
        finally:
            assist.close()


if __name__ == "__main__":
    unittest.main()

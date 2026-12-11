"""The helper's choices for acting without the mouse (assist_helper.py), testable anywhere; the real UI Automation
calls run in test_screen_assist_windows.py on a Windows desktop."""
from __future__ import annotations

import unittest
from unittest import mock

import assist_helper


class QuietHandsTests(unittest.TestCase):
    def test_setvalue_only_fills_an_empty_writable_native_field(self) -> None:
        self.assertEqual(assist_helper.typing_route("Edit", True, "", False), "SetValue")
        self.assertEqual(assist_helper.typing_route("combobox", True, "", False), "SetValue")
        for args in (("Edit", True, "draft", False),   # text is already there: type at the caret like a person
                     ("Edit", False, "", False),       # read-only
                     ("Edit", True, "", True),         # a web page may not notice a value set from outside
                     ("Document", True, "", False),    # rich editors: keys
                     ("Edit", True, None, False)):     # no Value pattern
            self.assertEqual(assist_helper.typing_route(*args), "keys", args)

    def test_a_left_click_tries_invoke_first(self) -> None:
        self.assertEqual(assist_helper.PRESS_PATTERNS[0], "Invoke")

    def test_only_a_quiet_request_goes_the_quiet_way(self) -> None:
        element = {"role": "button", "name": "Save", "rect": [1, 2, 3, 4]}
        with mock.patch.object(assist_helper, "_quiet_click", return_value={"how": "Invoke"}) as quiet, \
                mock.patch.object(assist_helper, "_glide_and_click") as glide:
            answer = assist_helper._handle({"cmd": "click", "hwnd": 1, "x": 2, "y": 3, "quiet": True, "element": element}, None)
            self.assertEqual(answer, {"how": "Invoke"})
            quiet.assert_called_once_with(1, element, 2, 3, "left")
            glide.assert_not_called()
            assist_helper._handle({"cmd": "click", "hwnd": 1, "x": 2, "y": 3}, None)
            glide.assert_called_once_with(1, 2, 3, "left")
        with mock.patch.object(assist_helper, "_quiet_type", return_value={"how": "SetValue"}) as quiet, \
                mock.patch.object(assist_helper, "_type", return_value={"value": "hi"}) as typed:
            assist_helper._handle({"cmd": "type", "hwnd": 1, "x": 2, "y": 3, "text": "hi", "quiet": True, "element": element}, None)
            quiet.assert_called_once_with(1, element, 2, 3, "hi")
            assist_helper._handle({"cmd": "type", "hwnd": 1, "x": 2, "y": 3, "text": "hi"}, None)
            typed.assert_called_once_with(1, 2, 3, "hi")

    def test_a_right_click_or_an_unfound_control_falls_back_to_the_mouse(self) -> None:
        element = {"role": "button", "name": "Save", "rect": [1, 2, 3, 4]}
        with mock.patch.object(assist_helper, "_with_control", return_value=None) as find, \
                mock.patch.object(assist_helper, "_glide_and_click") as glide, \
                mock.patch.dict("sys.modules", {"comtypes": mock.MagicMock(COMError=OSError)}):
            self.assertEqual(assist_helper._quiet_click(1, element, 2, 3, "right"), {"how": "mouse"})
            find.assert_not_called()
            self.assertEqual(assist_helper._quiet_click(1, element, 2, 3, "left"), {"how": "mouse"})
            self.assertEqual(glide.call_count, 2)

    def test_a_press_that_opened_a_waiting_window_counts_as_done(self) -> None:
        with mock.patch.object(assist_helper, "_with_control", return_value=assist_helper.STILL_BUSY), \
                mock.patch.object(assist_helper, "_glide_and_click") as glide, \
                mock.patch.dict("sys.modules", {"comtypes": mock.MagicMock(COMError=OSError)}):
            self.assertEqual(assist_helper._quiet_click(1, {}, 2, 3, "left"), {"how": "Invoke"})
            glide.assert_not_called()

    def _run_with_control(self, find_seconds: float, act_seconds: float) -> tuple[object, list]:
        import threading
        import time
        acted: list = []
        finished = threading.Event()

        def find(*_args):
            time.sleep(find_seconds)
            return "control"

        def action(control, _uia):
            acted.append(control)
            time.sleep(act_seconds)
            finished.set()
            return "Invoke"

        stubs = {"comtypes": mock.MagicMock(), "pywinauto": mock.MagicMock(), "pywinauto.uia_defines": mock.MagicMock()}
        with mock.patch.dict("sys.modules", stubs), mock.patch.object(assist_helper, "QUIET_WAIT_SECONDS", 0.2), \
                mock.patch.object(assist_helper, "_find_control", side_effect=find), \
                mock.patch.object(assist_helper, "_window_thread", return_value=7), \
                mock.patch.dict(assist_helper._held, clear=True):
            answer = assist_helper._with_control(1, {}, action)
            time.sleep(find_seconds + 0.1)  # long enough for an abandoned search to finish
        finished.wait(1)
        return answer, acted

    def test_a_slow_search_is_abandoned_and_never_acts_later(self) -> None:
        answer, acted = self._run_with_control(find_seconds=0.4, act_seconds=0)
        self.assertIsNone(answer)  # the mouse takes over
        self.assertEqual(acted, [])

    def test_only_a_press_already_under_way_counts_as_busy(self) -> None:
        answer, acted = self._run_with_control(find_seconds=0, act_seconds=0.4)
        self.assertEqual(answer, assist_helper.STILL_BUSY)
        self.assertEqual(acted, ["control"])


class HeldWindowTests(unittest.TestCase):
    """A press that opened a modal box is still running: the window it pressed doesn't answer UI Automation until the
    box closes, so looking at it again goes through the box, with a time limit, never hanging the helper."""

    def setUp(self) -> None:
        import threading
        self.box_closed = threading.Event()
        self.press = threading.Thread(target=self.box_closed.wait, daemon=True)
        self.press.start()
        self.addCleanup(self.box_closed.set)
        stubs = {"comtypes": mock.MagicMock(), "pywinauto": mock.MagicMock(), "pywinauto.uia_defines": mock.MagicMock()}
        for patcher in (mock.patch.dict("sys.modules", stubs), mock.patch.dict(assist_helper._held, {7: self.press}, clear=True),
                        mock.patch.object(assist_helper, "_window_thread", return_value=7),
                        mock.patch.object(assist_helper, "_new_client"),
                        mock.patch.object(assist_helper, "_win32_box", return_value=None),
                        mock.patch.object(assist_helper.ctypes, "windll", create=True),
                        mock.patch.object(assist_helper, "HELD_LOOK_SECONDS", 0.3)):
            patcher.start()
            self.addCleanup(patcher.stop)
        assist_helper.ctypes.windll.user32.GetLastActivePopup.return_value = 99  # the box

    def test_the_box_is_read_instead_of_the_held_window(self) -> None:
        box = {"window_title": "Question", "elements": [{"role": "button", "name": "OK", "rect": [0, 0, 9, 9]}]}
        with mock.patch.object(assist_helper, "_snapshot", return_value=box) as snapshot:
            self.assertEqual(assist_helper._handle({"cmd": "snapshot", "hwnd": 5}, None), box)
        self.assertEqual(snapshot.call_args.args[0], 99)

    def test_a_plain_windows_box_is_read_with_window_messages_and_clicked_with_the_mouse(self) -> None:
        box = {"window_title": 'Nova Test Question (it says: "Keep it?")', "text": "Keep it?",
               "elements": [{"role": "Button", "name": "OK", "rect": [10, 10, 80, 30]}]}
        with mock.patch.object(assist_helper, "_win32_box", return_value=box) as read_box, \
                mock.patch.object(assist_helper, "_snapshot") as snapshot:
            seen = assist_helper._handle({"cmd": "snapshot", "hwnd": 5}, None)
            said = assist_helper._handle({"cmd": "text", "hwnd": 5}, None)
        read_box.assert_called_with(99)
        snapshot.assert_not_called()  # UI Automation is never asked: it would wait for the box
        self.assertEqual(seen, {"window_title": box["window_title"], "elements": box["elements"]})
        self.assertEqual(said, {"window_title": box["window_title"], "text": "Keep it?"})
        with mock.patch.object(assist_helper, "_with_control") as quiet, \
                mock.patch.object(assist_helper, "_glide_and_click") as glide:
            self.assertEqual(assist_helper._quiet_click(5, box["elements"][0], 45, 20, "left"), {"how": "mouse"})
        quiet.assert_not_called()
        glide.assert_called_once_with(99, 45, 20, "left")  # the box gets the focus, not the window it blocks

    def test_a_box_that_doesnt_answer_either_fails_fast(self) -> None:
        import time
        with mock.patch.object(assist_helper, "_text", side_effect=lambda *_a, **_k: self.box_closed.wait(5)):
            started = time.monotonic()
            with self.assertRaises(TimeoutError):
                assist_helper._handle({"cmd": "text", "hwnd": 5, "limit": 100}, None)
        self.assertLess(time.monotonic() - started, 2)

    def test_once_the_box_is_closed_the_window_is_read_as_usual(self) -> None:
        self.box_closed.set()
        self.press.join(1)
        with mock.patch.object(assist_helper, "_snapshot", return_value={"elements": []}) as snapshot:
            assist_helper._handle({"cmd": "snapshot", "hwnd": 5}, None)
        snapshot.assert_called_once_with(5)
        self.assertEqual(assist_helper._held, {})


if __name__ == "__main__":
    unittest.main()

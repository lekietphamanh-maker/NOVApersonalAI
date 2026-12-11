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
                mock.patch.object(assist_helper, "_find_control", side_effect=find):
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


if __name__ == "__main__":
    unittest.main()

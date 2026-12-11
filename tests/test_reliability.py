from __future__ import annotations

import http.client
import io
import logging
import logging.handlers
import tempfile
import unittest
from pathlib import Path

import nova_log
from atomic_file import atomic_write
import tool_registry
import tools
from guards.body import body_length, read_body
from memory import Memory


class LogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp())
        self.path = nova_log.start(self.folder)
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        for handler in list(nova_log.LOG.handlers):
            if isinstance(handler, logging.handlers.RotatingFileHandler):
                handler.close()
                nova_log.LOG.removeHandler(handler)

    def test_lines_and_tracebacks_are_redacted_before_they_reach_the_file(self) -> None:
        key = "sk-ant-api03-" + "k" * 40
        try:
            raise OSError(f"the server refused {key}")
        except OSError:
            nova_log.LOG.warning("calling with %s failed", key, exc_info=True)
        written = self.path.read_text(encoding="utf-8")
        self.assertIn("failed", written)
        self.assertIn("Traceback", written)
        self.assertNotIn(key, written)

    def test_starting_twice_keeps_one_file_handler(self) -> None:
        nova_log.start(self.folder)
        handlers = [handler for handler in nova_log.LOG.handlers if isinstance(handler, logging.handlers.RotatingFileHandler)]
        self.assertEqual(len(handlers), 1)


class ToolFailureTests(unittest.TestCase):
    def test_a_tool_that_raises_becomes_a_result_the_brain_can_explain(self) -> None:
        def broken(_name, _arguments, _context):
            raise OSError("the disk is full")
        definition = {"type": "function", "function": {"name": "test_broken_tool", "description": "x",
                                                       "parameters": {"type": "object", "properties": {}}}}
        tool_registry.register([definition], broken, validate=False)
        self.addCleanup(tool_registry._RUNS.pop, "test_broken_tool", None)
        with tempfile.TemporaryDirectory() as folder:
            result = tools.execute_tool("test_broken_tool", {}, Memory(Path(folder) / "m.sqlite3"), lambda *_: True)
        self.assertTrue(result.startswith(tools.TOOL_FAILED))
        self.assertIn("the disk is full", result)


class AtomicSaveTests(unittest.TestCase):
    def test_a_save_that_fails_halfway_keeps_the_old_file_whole_and_leaves_nothing_behind(self) -> None:
        folder = Path(tempfile.mkdtemp())
        target = folder / "settings.json"
        atomic_write(target, '{"version": 1}')
        with self.assertRaises(UnicodeEncodeError):
            atomic_write(target, '{"name": "Nguyễn"}', encoding="ascii")
        self.assertEqual(target.read_text(encoding="utf-8"), '{"version": 1}')
        self.assertEqual([item.name for item in folder.iterdir()], ["settings.json"])
        atomic_write(target, '{"version": 2}')
        self.assertEqual(target.read_text(encoding="utf-8"), '{"version": 2}')


class BodyLengthTests(unittest.TestCase):
    def test_a_length_that_isnt_a_number_is_refused_not_a_crash(self) -> None:
        for given, expected in (("12", 12), ("", 0), (None, 0), ("12abc", -1), ("-5", -5)):
            headers = http.client.HTTPMessage()
            if given is not None:
                headers["Content-Length"] = given
            self.assertEqual(body_length(headers), expected, given)

    def test_the_whole_body_is_read_even_when_it_is_refused(self) -> None:
        # A reply sent with bytes still unread makes the OS reset the connection: the client loses the 401.
        for size, keep, kept in ((10, 64, b"x" * 10), (100, 64, None), (0, 64, None)):
            headers = http.client.HTTPMessage()
            headers["Content-Length"] = str(size)
            stream = io.BytesIO(b"x" * size + b"NEXT")
            self.assertEqual(read_body(stream, headers, keep), kept, size)
            self.assertEqual(stream.read(), b"NEXT", size)


if __name__ == "__main__":
    unittest.main()

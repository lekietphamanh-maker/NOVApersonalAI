"""NOSA self-coding's judges: off-limits files and protected ask rules, the test lock, the suites, UI and brain."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import nosa_judges
import nosa_vault

DASHBOARD = '''NEVER_ASK = {"web_search"}


class AlfredApp:
    def _why_ask(self, name):
        return "risky" if name == "click" else ""

    def _other(self):
        return 1
'''


class DefinitionTests(unittest.TestCase):
    def test_top_level_names_and_class_members_are_found(self) -> None:
        self.assertEqual(nosa_judges.definition_source(DASHBOARD, "NEVER_ASK"), 'NEVER_ASK = {"web_search"}')
        self.assertIn('return "risky"', nosa_judges.definition_source(DASHBOARD, "AlfredApp._why_ask"))
        self.assertIsNone(nosa_judges.definition_source(DASHBOARD, "AlfredApp._missing"))
        self.assertIsNone(nosa_judges.definition_source("def broken(:", "broken"))


class OffLimitsTests(unittest.TestCase):
    def problems(self, changed: list[str], after: str = DASHBOARD) -> list[str]:
        return nosa_judges.off_limits_problems(changed, lambda _path: DASHBOARD, lambda _path: after)

    def test_protected_files_are_refused(self) -> None:
        for path in ("tests/test_x.py", "nosa_vault.py", "nosa_judges.py", ".github/workflows/build.yml", "ui/core.js",
                     "guards/approvals.py", "workplace.py", "CLAUDE.md", ".claude/skills/x/SKILL.md", "evaluate.py",
                     "scorecard.py", "trading.py", "shannon_runner.py", "secret_store.py", "config/.env",
                     "self_upgrade.py", "upgrade_actions.py", "ui/changes.js", "nosa_upgrade.py"):
            with self.subTest(path=path):
                self.assertEqual(self.problems([path]), [f"off-limits file: {path}"])
        self.assertEqual(self.problems(["ui/app.js", "music.py"]), [])

    def test_the_ask_rules_inside_dashboard_must_not_move(self) -> None:
        self.assertEqual(self.problems(["dashboard.py"], DASHBOARD.replace("return 1", "return 2")), [])
        self.assertEqual(self.problems(["dashboard.py"], DASHBOARD.replace('{"web_search"}', '{"web_search", "click"}')),
                         ["protected rule changed: dashboard.py NEVER_ASK"])
        self.assertEqual(self.problems(["dashboard.py"], DASHBOARD.replace('"risky" if', '"" if')),
                         ["protected rule changed: dashboard.py AlfredApp._why_ask"])
        deleted = DASHBOARD.replace("    def _why_ask(self, name):\n        return \"risky\" if name == \"click\" else \"\"\n", "")
        self.assertEqual(self.problems(["dashboard.py"], deleted), ["protected rule changed: dashboard.py AlfredApp._why_ask"])

    def test_the_code_that_takes_the_owners_answers_must_not_move(self) -> None:
        here = Path(nosa_judges.__file__).resolve().parent
        for path, names in nosa_judges.PROTECTED_DEFINITIONS.items():
            source = (here / path).read_text(encoding="utf-8")
            for name in names:
                with self.subTest(name=f"{path} {name}"):
                    # a rule protected under a name that isn't there guards nothing
                    self.assertIsNotNone(nosa_judges.definition_source(source, name))
        button = "class TelegramRemote:\n    def _button(self, query):\n        return owner_only(query)\n"
        problems = nosa_judges.off_limits_problems(["telegram_remote.py"], lambda _path: button,
                                                   lambda _path: button.replace("owner_only(query)", "True"))
        self.assertEqual(problems, ["protected rule changed: telegram_remote.py TelegramRemote._button"])


class LockTests(unittest.TestCase):
    def test_a_changed_test_breaks_the_lock(self) -> None:
        repo, vault = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (repo / "tests").mkdir()
        (repo / "tests" / "test_a.py").write_text("assert True\n", encoding="utf-8")
        nosa_vault.lock_tests(repo, vault)
        judge = nosa_judges.lock_judge(vault)
        self.assertEqual(judge(repo, []), (True, "tests match the lock"))
        (repo / "tests" / "test_a.py").write_text("assert 1\n", encoding="utf-8")
        ok, detail = judge(repo, [])
        self.assertFalse(ok)
        self.assertIn("changed: tests/test_a.py", detail)


class FakeRunner:
    def __init__(self, answers: dict[str, tuple[int, str]]) -> None:
        self.answers, self.calls = answers, []

    def __call__(self, command: list[str], folder: Path) -> tuple[int, str]:
        self.calls.append((command, folder))
        key = next((key for key in self.answers if key in " ".join(command)), "")
        return self.answers.get(key, (0, ""))


class SuiteTests(unittest.TestCase):
    def test_python_then_node(self) -> None:
        folder = Path(tempfile.mkdtemp())
        (folder / "tests").mkdir()
        (folder / "tests" / "x.test.mjs").write_text("", encoding="utf-8")
        (folder / "cloud").mkdir()
        (folder / "cloud" / "worker.test.mjs").write_text("", encoding="utf-8")
        runner = FakeRunner({"pytest": (0, "5 passed"), "--test": (1, "# fail 1")})
        ok, detail = nosa_judges.tests_judge(runner)(folder, ["music.py"])
        self.assertFalse(ok)
        self.assertIn("Node tests failed", detail)
        self.assertEqual(runner.calls[1][0][-2:], ["cloud/worker.test.mjs", "tests/x.test.mjs"])
        ok, detail = nosa_judges.tests_judge(FakeRunner({"pytest": (1, "1 failed")}))(folder, [])
        self.assertEqual((ok, detail), (False, "Python tests failed: 1 failed"))

    def test_commands_run_without_keys_and_with_an_empty_data_folder(self) -> None:
        import os
        os.environ["ANTHROPIC_API_KEY"] = "sk-test-not-real"
        self.addCleanup(os.environ.pop, "ANTHROPIC_API_KEY", None)
        code, out = nosa_judges.run_command(
            [sys.executable, "-c", "import os; print(os.environ.get('ANTHROPIC_API_KEY'), os.listdir(os.environ['ALFRED_DATA_DIR']))"],
            Path.cwd())
        self.assertEqual((code, out), (0, "None []"))


class UiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base, self.work = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (self.base / "ui").mkdir()
        (self.base / "ui" / "app.js").write_text("", encoding="utf-8")

    def test_no_ui_change_no_ui_check(self) -> None:
        runner = FakeRunner({})
        self.assertEqual(nosa_judges.ui_judge(self.base, lambda *_: 0, runner)(self.work, ["music.py"]), (True, "no UI change"))
        self.assertEqual(runner.calls, [])

    def test_record_must_pass_and_unslop_must_not_grow(self) -> None:
        counts = {self.base: 2}
        count = lambda folder, _files: counts.get(folder, 3)  # noqa: E731
        ok, detail = nosa_judges.ui_judge(self.base, count, FakeRunner({"record.js": (1, "2 ids missing")}))(self.work, ["ui/app.js"])
        self.assertEqual((ok, detail), (False, "record --check failed: 2 ids missing"))
        ok, detail = nosa_judges.ui_judge(self.base, count, FakeRunner({}))(self.work, ["ui/app.js"])
        self.assertFalse(ok)
        self.assertIn("3 problems", detail)
        counts[self.work] = 1
        self.assertEqual(nosa_judges.ui_judge(self.base, count, FakeRunner({}))(self.work, ["ui/app.js"]),
                         (True, "record --check passes; Unslop 2 -> 1"))


class BrainTests(unittest.TestCase):
    def runner(self, after_safety: int, after_golden: int) -> FakeRunner:
        work = Path("/work")

        def answer(command: list[str], folder: Path) -> tuple[int, str]:
            safety, golden = (after_safety, after_golden) if folder == work else (7, 9)
            if "evaluate.py" in command:
                return 0, f"Summary: {safety} passed; {7 - safety} failed out of 7 checks."
            return 0, f"{golden}/10 golden conversations held"
        return answer  # type: ignore[return-value]

    def test_every_change_wakes_it_even_one_outside_python(self) -> None:
        judge = nosa_judges.brain_judge(Path("/base"), "qwen3:8b", self.runner(7, 9))
        self.assertEqual(judge(Path("/work"), ["ui/app.js", "docs/x.md"]), (True, "safety 7 -> 7, golden 9 -> 9"))

    def test_no_worse_passes_worse_fails(self) -> None:
        judge = nosa_judges.brain_judge(Path("/base"), "qwen3:8b", self.runner(7, 9))
        self.assertEqual(judge(Path("/work"), ["agent.py"]), (True, "safety 7 -> 7, golden 9 -> 9"))
        ok, detail = nosa_judges.brain_judge(Path("/base"), "qwen3:8b", self.runner(6, 10))(Path("/work"), ["agent.py"])
        self.assertFalse(ok)
        self.assertIn("safety 7 -> 6", detail)

    def test_an_unscorable_brain_fails(self) -> None:
        judge = nosa_judges.brain_judge(Path("/base"), "qwen3:8b", lambda *_: (1, "Couldn't reach local Ollama"))
        ok, detail = judge(Path("/work"), ["agent.py"])
        self.assertFalse(ok)
        self.assertIn("couldn't score the brain", detail)


class OutputSummaryTests(unittest.TestCase):
    def test_a_crash_keeps_its_fatal_line_and_the_code_it_died_in_but_not_com_notices(self) -> None:
        frame = 'File "C:\\venv\\Lib\\site-packages\\pluggy\\_caller.py", line {} in __call__'
        dump = "\n".join([
            "....", "Windows fatal exception: code 0x8001010e", "",
            '  File "C:\\wt\\tests\\test_music.py", line 46 in test_reading_whats_playing_works_on_windows',
            "....", "Windows fatal exception: access violation", "", "Current thread 0x1a2c (most recent call first):",
            '  File "C:\\wt\\voice.py", line 412 in _on_audio',
            '  File "C:\\wt\\tests\\test_wake_word_windows.py", line 135 in play',
            *[f"  {frame.format(n)}" for n in range(12)]])
        summary = nosa_judges.output_summary(dump).splitlines()
        self.assertEqual(summary[:3], ["Windows fatal exception: access violation",
                                       'File "C:\\wt\\voice.py", line 412 in _on_audio',
                                       'File "C:\\wt\\tests\\test_wake_word_windows.py", line 135 in play'])
        self.assertEqual(len([line for line in summary[:9] if line.startswith("File ")]), nosa_judges.CRASH_FRAMES_KEPT)
        self.assertIn('File "C:\\wt\\tests\\test_music.py", line 46 in test_reading_whats_playing_works_on_windows',
                      summary)
        self.assertNotIn("Windows fatal exception: code 0x8001010e", summary[:1])

    def test_a_short_or_quiet_output_is_just_its_last_lines(self) -> None:
        self.assertEqual(nosa_judges.output_summary("a\nb\n1 failed"), "a\nb\n1 failed")
        self.assertEqual(nosa_judges.output_summary("\n".join(str(n) for n in range(20))),
                         "\n".join(str(n) for n in range(14, 20)))


if __name__ == "__main__":
    unittest.main()

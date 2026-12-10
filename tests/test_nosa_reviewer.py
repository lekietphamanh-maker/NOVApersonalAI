import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import nosa_reviewer
from nosa_reviewer import Finding, parse_findings, review

DAY = datetime(2026, 12, 10, 2, 0)


def tiny_repo(root: Path) -> None:
    (root / "ui").mkdir()
    (root / "memory.py").write_text("def add_fact():\n    pass\n", encoding="utf-8")
    (root / "agent.py").write_text("import memory\n", encoding="utf-8")
    (root / "ui" / "app.js").write_text("function render() {}\n", encoding="utf-8")


class ParseTests(unittest.TestCase):
    def test_findings_are_checked_field_by_field_and_kept_to_the_slice(self) -> None:
        answer = """Here you go:
```json
[{"file": "agent.py", "line": "3", "severity": "critical", "kind": "bug", "finding": "x  is\\nnever set", "fix": "set x", "safe_fix": "yes"},
 {"file": "elsewhere.py", "line": 1, "severity": "minor", "kind": "bug", "finding": "out of slice", "fix": "", "safe_fix": true},
 {"file": "memory.py", "line": 9, "severity": "huge", "kind": "vibes", "finding": "unused import os", "fix": "drop it", "safe_fix": true},
 {"file": "memory.py", "finding": ""}, "junk"]
```"""
        found = parse_findings(answer, {"agent.py", "memory.py"})
        self.assertEqual([(f.file, f.line, f.severity, f.kind, f.finding, f.safe_fix) for f in found],
                         [("agent.py", 3, "critical", "bug", "x is never set", False),
                          ("memory.py", 9, "minor", "other", "unused import os", True)])

    def test_prose_or_broken_json_gives_nothing(self) -> None:
        self.assertEqual(parse_findings("All good, nothing to report.", {"a.py"}), [])
        self.assertEqual(parse_findings("[{oops", {"a.py"}), [])


class ReviewRunTests(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo, self.vault = Path(scratch.name) / "repo", Path(scratch.name) / "vault"
        self.repo.mkdir()
        tiny_repo(self.repo)
        self.asked: list[str] = []

    def ask(self, task: str, folder: Path) -> str:
        self.asked.append(task)
        if "agent.py" in task:
            return json.dumps([{"file": "agent.py", "line": 1, "severity": "noticeable", "kind": "dead-code",
                                "finding": "Nothing uses this import.", "fix": "Remove it.", "safe_fix": True}])
        return "[]"

    @staticmethod
    def no_ui_check(_repo: Path, _files: list[str]) -> list[Finding]:
        return []

    def test_a_run_writes_the_report_records_its_time_and_waits_three_days(self) -> None:
        line = review(self.repo, self.vault, None, now=DAY, ask=self.ask, detector=self.no_ui_check)
        self.assertIn("1 findings (1 safe)", line)
        report = (self.vault / "reviews" / "review-20261210.md").read_text(encoding="utf-8")
        self.assertIn("Safe for self-coding", report)
        self.assertIn("`agent.py:1`", report)
        self.assertEqual(json.loads((self.vault / "reviews" / "review-20261210.json").read_text())[0]["kind"], "dead-code")
        self.assertTrue(all("Files to review" in task for task in self.asked))

        self.assertTrue(review(self.repo, self.vault, None, now=DAY + timedelta(days=1), ask=self.ask).startswith("Not due"))
        self.assertIn("Reviewed", review(self.repo, self.vault, None, now=DAY + timedelta(days=3), ask=self.ask,
                                         detector=self.no_ui_check))

    def test_the_daily_budget_stops_a_forced_run_and_no_claude_code_means_no_run(self) -> None:
        for hour in (1, 2):
            review(self.repo, self.vault, None, now=DAY.replace(hour=hour), force=True, ask=self.ask,
                   detector=self.no_ui_check)
        self.assertIn("already ran 2 times today", review(self.repo, self.vault, None, now=DAY.replace(hour=3),
                                                          force=True, ask=self.ask))
        self.assertIn("isn't installed", review(self.repo, Path(self.vault.parent, "other"), None, now=DAY))

    def test_a_failed_slice_is_reported_and_the_rest_still_run(self) -> None:
        def flaky(task: str, folder: Path) -> str:
            if "memory.py" in task:
                raise RuntimeError("Claude Code stopped: rate limited")
            return "[]"
        line = review(self.repo, self.vault, None, now=DAY, ask=flaky, detector=self.no_ui_check)
        self.assertIn("slice(s) failed", line)
        self.assertIn("rate limited", (self.vault / "reviews" / "review-20261210.md").read_text(encoding="utf-8"))

    def test_slices_rotate_from_run_to_run(self) -> None:
        state: dict = {}
        code_map = nosa_reviewer.build(self.repo)
        first, state["next_slice"] = nosa_reviewer.next_slices(code_map, state, count=1)
        second, _ = nosa_reviewer.next_slices(code_map, state, count=1)
        self.assertNotEqual(first, second)


class ReadOnlyRouteTests(unittest.TestCase):
    def test_the_reviewer_reaches_claude_code_with_its_own_words_and_read_only_tools(self) -> None:
        import claude_code
        calls: list[tuple[list[str], str]] = []

        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
            calls.append((command, str(kwargs["input"])))
            return subprocess.CompletedProcess(command, 0, "[]", "")
        claude_code.run("Files to review:", Path("."), "claude", runner=fake_run,
                        instructions=nosa_reviewer.INSTRUCTIONS, tools=nosa_reviewer.READ_ONLY_TOOLS)
        command, sent = calls[0]
        self.assertEqual(command[command.index("--allowedTools") + 1], "Read,Glob,Grep")
        self.assertNotIn("--permission-mode", command)
        self.assertTrue(sent.startswith("You are NOSA's Reviewer"))
        claude_code.run("x", Path("."), "claude", runner=fake_run)
        self.assertTrue(calls[1][1].startswith(claude_code.INSTRUCTIONS))


class UnslopTests(unittest.TestCase):
    def test_only_label_and_alt_fixes_count_as_safe_and_only_ui_files_are_scanned(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            repo = Path(scratch)
            detector = repo / ".claude" / "skills" / "unslop-anything" / "scripts" / "detect.js"
            detector.parent.mkdir(parents=True)
            detector.write_text("", encoding="utf-8")
            seen: list[list[str]] = []

            def fake_node(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess:
                seen.append(command)
                findings = [{"rule": "placeholder-label", "file": "ui/index.html", "line": 4, "severity": "noticeable",
                             "message": "Placeholder only.", "fix": "Add a label."},
                            {"rule": "glow-shadow", "file": "ui/index.html", "line": 9, "severity": "minor",
                             "message": "Glow.", "fix": "Tone it down."}]
                return subprocess.CompletedProcess(command, 0, json.dumps({"findings": findings}), "")

            found = nosa_reviewer.unslop_findings(repo, ["agent.py", "ui/index.html"], runner=fake_node)
            self.assertEqual([(f.finding.split(":")[0], f.safe_fix, f.source) for f in found],
                             [("placeholder-label", True, "unslop"), ("glow-shadow", False, "unslop")])
            self.assertNotIn("agent.py", seen[0])
            self.assertEqual(nosa_reviewer.unslop_findings(repo, ["agent.py"], runner=fake_node), [])


if __name__ == "__main__":
    unittest.main()

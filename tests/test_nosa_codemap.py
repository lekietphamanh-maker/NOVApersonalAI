import json
import tempfile
import unittest
from pathlib import Path

from nosa_codemap import build

REPO = Path(__file__).resolve().parents[1]


class CodeMapTests(unittest.TestCase):
    def test_a_small_repo_maps_imports_both_ways_and_skips_tests(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "guards").mkdir()
            (root / "tests").mkdir()
            (root / "ui").mkdir()
            (root / "memory.py").write_text("def add_fact():\n    pass\n", encoding="utf-8")
            (root / "agent.py").write_text("import memory\nfrom guards import ssrf\nclass Agent:\n    pass\n", encoding="utf-8")
            (root / "guards" / "__init__.py").write_text("", encoding="utf-8")
            (root / "guards" / "ssrf.py").write_text("import os\n", encoding="utf-8")
            (root / "tests" / "test_agent.py").write_text("import agent\n", encoding="utf-8")
            (root / "ui" / "app.js").write_text('import { orb } from "./core.js";\nfunction render() {}\n', encoding="utf-8")
            (root / "ui" / "core.js").write_text("export function orb() {}\n", encoding="utf-8")
            (root / "broken.py").write_text("def (:\n", encoding="utf-8")

            code_map = build(root)
            self.assertNotIn("tests/test_agent.py", code_map.modules)
            self.assertEqual(code_map.modules["agent.py"].imports, {"memory.py", "guards/__init__.py", "guards/ssrf.py"})
            self.assertEqual(code_map.modules["agent.py"].defines, ["Agent"])
            self.assertEqual(code_map.imported_by("memory.py"), ["agent.py"])
            self.assertEqual(code_map.modules["ui/app.js"].imports, {"ui/core.js"})
            self.assertEqual(code_map.modules["ui/app.js"].defines, ["render"])
            self.assertEqual(code_map.modules["broken.py"].imports, set())
            self.assertEqual(json.loads(code_map.to_json())["memory.py"]["imported_by"], ["agent.py"])

    def test_novas_own_slices_cover_every_module_once_and_keep_to_the_budget(self) -> None:
        code_map = build(REPO)
        self.assertIn("dashboard.py", code_map.modules)
        self.assertIn("agent.py", code_map.modules["dashboard.py"].imports)
        self.assertIn("ui/app.js", code_map.modules)
        slices = code_map.slices(budget=2500)
        placed = [name for group in slices for name in group]
        self.assertEqual(sorted(placed), sorted(code_map.modules))
        for group in slices:
            if len(group) > 1:
                self.assertLessEqual(sum(code_map.modules[name].lines for name in group), 2500, group)


if __name__ == "__main__":
    unittest.main()

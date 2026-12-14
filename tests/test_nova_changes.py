"""The Changes tab's timeline, from the files NOSA writes, newest first."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import failure_notes
import nosa_auto
import nova_changes


class TimelineTests(unittest.TestCase):
    def test_every_source_lands_in_one_timeline(self) -> None:
        vault, data = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        auto = vault / "auto"
        (vault / "selfcoding").mkdir(parents=True)
        nosa_auto.AutoLedger(vault).add(nosa_auto.Applied("a1", "Volume step", "b", "1", "2", "2026-12-14T03:31", "", ["music.py"]))
        nosa_auto.AutoLedger(vault).add(nosa_auto.Applied("a2", "Smoother map", "b", "2", "3", "2026-12-13T03:31", "", ["maps.py"],
                                                          state=nosa_auto.ROLLED_BACK, note="new failures in maps.py"))
        (auto / "changelog.md").write_text(
            "- 2026-12-14 03:31 **added to the live Nova (1 file(s)); watched for 24 h** Volume step (owner) -> proposals/x.md\n"
            "- 2026-12-14 03:50 **rejected by a gate** Bigger font (iwt) -> proposals/y.md\n", encoding="utf-8")
        (vault / "selfcoding" / "changelog.md").write_text(
            "- 2026-12-10 03:30 **ready for review** Fix typo (reviewer) -> proposals/z.md\n", encoding="utf-8")
        nosa_auto.note_alert(vault, "Rolled back Smoother map: new failures in maps.py.", datetime(2026, 12, 13, 9, 0))
        (auto / "shannon_due.json").write_text(json.dumps([{"at": "2026-12-12T03:31", "change": "HUD tweak",
                                                            "files": ["ui/app.js"]}]), encoding="utf-8")
        failure_notes.note(data, "open obs", "Nova said she couldn't do it", datetime(2026, 12, 11, 20, 0))
        nosa_auto.pause(vault, "stopped by you")

        result = nova_changes.timeline(vault, data)
        self.assertEqual("stopped by you", result["paused"])
        self.assertEqual(1, result["watching"])
        kinds = [(item["kind"], item["title"]) for item in result["items"]]
        self.assertEqual([("rejected", "Bigger font"), ("watching", "Volume step"),
                          ("alert", "Rolled back Smoother map: new failures in maps.py."),
                          ("rolled back", "Smoother map"), ("shannon due", "Shannon check due: HUD tweak"),
                          ("failed request", "open obs"), ("proposal", "Fix typo")], kinds)
        self.assertEqual({"failure": 3, "change": 2, "alert": 2}, result["counts"])

    def test_the_main_pc_shows_the_laptops_auto_mode_through_the_shared_folder(self) -> None:
        laptop_vault, shared, data = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        nosa_auto.AutoLedger(laptop_vault).add(nosa_auto.Applied("a1", "Volume step", "b", "1", "2", "2026-12-14T03:31", "",
                                                                 ["music.py"]))
        nova_changes.publish(laptop_vault, data, shared, "LAPTOP", datetime(2026, 12, 14, 4, 0))
        failure_notes.note(data, "open obs", "Nova said she couldn't do it", datetime(2026, 12, 14, 9, 0))

        main_pc = nova_changes.timeline(Path(tempfile.mkdtemp()) / "no-auto", data, shared, "DESKTOP")
        self.assertFalse(main_pc["runs_auto"])
        self.assertEqual([{"pc": "LAPTOP", "paused": "", "at": "2026-12-14T04:00", "watching": 1, "runs_auto": True}],
                         main_pc["others"])
        self.assertEqual([("failed request", None), ("watching", "LAPTOP")],
                         [(item["kind"], item.get("pc")) for item in main_pc["items"]])
        self.assertEqual([], nova_changes.timeline(laptop_vault, data, shared, "LAPTOP")["others"])

    def test_an_empty_vault_is_an_empty_timeline(self) -> None:
        result = nova_changes.timeline(Path(tempfile.mkdtemp()) / "missing", Path(tempfile.mkdtemp()))
        self.assertEqual([], result["items"])
        self.assertEqual("", result["paused"])


if __name__ == "__main__":
    unittest.main()

"""scripts/nosa_writer_access.ps1 on throwaway folders, with Windows' built-in Guest account standing in for nosa-writer.
Needs an admin process (GitHub's Windows runner is one); a normal window skips these."""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "nosa_writer_access.ps1"
STAND_IN = "Guest"
# Started from PowerShell 7 (as GitHub's runner does), Windows PowerShell inherits 7's module path and can't load
# Get-Acl. Without the variable it uses its own.
WINDOWS_POWERSHELL_ENV = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}


def _is_admin() -> bool:
    return sys.platform == "win32" and bool(ctypes.windll.shell32.IsUserAnAdmin())


def _powershell(command: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                          capture_output=True, text=True, timeout=300, env=WINDOWS_POWERSHELL_ENV)


@unittest.skipUnless(_is_admin(), "needs an admin process on Windows")
class WriterAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        if _powershell(f"Get-LocalUser -Name {STAND_IN}").returncode != 0:
            self.skipTest(f"this Windows has no {STAND_IN} account to stand in for nosa-writer")
        # resolve() turns a short 8.3 temp name (RUNNER~1) into the full one the script prints.
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.vault, self.live = self.root / "vault", self.root / "live"
        (self.vault / "backups").mkdir(parents=True)
        (self.vault / "backups" / "data.txt").write_text("harmless fixture")
        self.live.mkdir()
        self.work = self.root / "work"
        (self.root / "test" / "workspace" / "probe").mkdir(parents=True)

    def run_script(self, *, work: Path | None = None, protect: list[Path] | None = None,
                   account: str = STAND_IN) -> subprocess.CompletedProcess:
        folders = ",".join(str(path) for path in (protect or [self.vault, self.live]))
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                               "-Account", account, "-Work", str(work or self.work), "-Protect", folders,
                               "-TestRoot", str(self.root / "test")],
                              capture_output=True, text=True, timeout=300, env=WINDOWS_POWERSHELL_ENV)

    def stand_in_rules(self, path: Path) -> list[dict]:
        done = _powershell(
            f"$sid = (Get-LocalUser -Name {STAND_IN}).SID.Value; "
            f"$rules = @((Get-Acl -LiteralPath '{path}').GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]) | "
            "Where-Object { $_.IdentityReference.Value -eq $sid } | ForEach-Object { [pscustomobject]@{ "
            "type = \"$($_.AccessControlType)\"; rights = \"$($_.FileSystemRights)\"; "
            "inherits = \"$($_.InheritanceFlags)\"; inherited = $_.IsInherited } }); "
            # Windows PowerShell 5.1 has no -AsArray; -InputObject keeps a one-rule list a JSON list.
            "ConvertTo-Json -InputObject $rules -Compress")
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout or "[]")

    def test_the_protected_folders_and_whats_inside_deny_the_writer_everything(self) -> None:
        done = self.run_script()
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        for folder in self.vault, self.live:
            self.assertIn({"type": "Deny", "rights": "FullControl", "inherits": "ContainerInherit, ObjectInherit",
                           "inherited": False}, self.stand_in_rules(folder))
        inside = self.stand_in_rules(self.vault / "backups" / "data.txt")
        self.assertTrue(any(rule["type"] == "Deny" and rule["inherited"] for rule in inside), inside)
        workspace = self.stand_in_rules(self.work)
        self.assertTrue(any(rule["type"] == "Allow" and "Modify" in rule["rights"] for rule in workspace), workspace)
        self.assertTrue((self.root / "test" / "workspace" / "probe" / "nosa_isolation_probe.ps1").is_file())
        self.assertIn("-Protected", done.stdout)

    def test_running_it_again_changes_nothing_and_passes(self) -> None:
        self.assertEqual(0, self.run_script().returncode)
        before = self.stand_in_rules(self.vault)
        again = self.run_script()
        self.assertEqual(0, again.returncode, again.stdout + again.stderr)
        self.assertEqual(before, self.stand_in_rules(self.vault))

    def test_a_folder_inside_that_doesnt_inherit_is_named(self) -> None:
        apart = self.vault / "apart"
        apart.mkdir()
        self.assertEqual(0, subprocess.run(["icacls", str(apart), "/inheritance:d"], capture_output=True).returncode)
        done = self.run_script()
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertIn("don't inherit the Deny", done.stdout)
        self.assertIn(str(apart), done.stdout)

    def test_a_workspace_inside_a_protected_folder_is_refused_before_any_change(self) -> None:
        done = self.run_script(work=self.vault / "work")
        self.assertNotEqual(0, done.returncode)
        self.assertIn("overlap", done.stdout + done.stderr)
        self.assertFalse((self.vault / "work").exists())
        self.assertEqual([], self.stand_in_rules(self.vault))

    def test_a_missing_account_or_folder_is_refused_before_any_change(self) -> None:
        for done in (self.run_script(account="nosa-no-such-account"),
                     self.run_script(protect=[self.vault, self.root / "unplugged"])):
            self.assertNotEqual(0, done.returncode)
            self.assertFalse(self.work.exists())
            self.assertEqual([], self.stand_in_rules(self.vault))


if __name__ == "__main__":
    unittest.main()

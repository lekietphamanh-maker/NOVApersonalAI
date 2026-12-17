"""Keith's rules for self-coding, in <vault>/auto/policy.json. The writer is denied the Vault, so it can't change them.

A missing or unreadable file, or any value other than the exact ones below, gives the safe default (fail closed):
- "approval": "required" (default): auto mode never puts a change into the live Nova by itself; a change that passes
  every judge stays a proposal, named by its diff's SHA-256, for Keith to review. "automatic" is the 2026-12-13 mode.
- "third_party": false (default): no IWT requests, security advisories or other people's code become work.
- "reviewer": false (default): the nightly check and nosa_reviewer.py skip the Reviewer.
- "integrity_task": "expected" (default): on Windows, no NOSA job starts unless Windows shows Keith's
  "NovaVault Local Integrity" task. "absent" is for a Windows PC that doesn't run that task.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

FILE = Path("auto") / "policy.json"


@dataclass(frozen=True)
class Policy:
    approval_required: bool = True
    third_party: bool = False
    reviewer: bool = False
    integrity_task_expected: bool = True

    def line(self) -> str:
        return (f"Policy: approval {'required' if self.approval_required else 'automatic'}, third-party intake "
                f"{'on' if self.third_party else 'off'}, Reviewer {'on' if self.reviewer else 'off'}, integrity task "
                f"{'expected' if self.integrity_task_expected else 'absent'}.")


def load(vault: Path) -> Policy:
    try:
        raw = json.loads((vault / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Policy()
    if not isinstance(raw, dict):
        return Policy()
    return Policy(approval_required=raw.get("approval") != "automatic", third_party=raw.get("third_party") is True,
                  reviewer=raw.get("reviewer") is True,
                  integrity_task_expected=raw.get("integrity_task") != "absent")

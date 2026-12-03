"""llmfit (github.com/AlexsJones/llmfit, MIT) is an external tool that ranks local models by what the PC's hardware can
run. Nova has its own picker (hardware_advisor); when llmfit is installed, Nova can ask it for a second opinion. This
is optional and never required: if llmfit isn't there or fails, Nova uses its own choice, unchanged.

Nova shells out to the `llmfit` CLI (`llmfit recommend --json`) and reads the result; the binary stays external.
"""
from __future__ import annotations

import json
import subprocess
from typing import Any, Callable

Runner = Callable[..., Any]


def _run(args: list[str], runner: Runner, timeout: float) -> Any:
    return runner(args, capture_output=True, text=True, timeout=timeout)


def available(runner: Runner = subprocess.run) -> bool:
    """Is the llmfit CLI installed and runnable?"""
    try:
        done = _run(["llmfit", "--version"], runner, 8)
        return getattr(done, "returncode", 1) == 0
    except Exception:
        return False


def recommend(limit: int = 3, runner: Runner = subprocess.run) -> str | None:
    """llmfit's top models for this PC as a short line, or None when llmfit isn't available or gives nothing usable."""
    try:
        done = _run(["llmfit", "recommend", "--json"], runner, 60)
    except Exception:
        return None
    if getattr(done, "returncode", 1) != 0 or not getattr(done, "stdout", ""):
        return None
    try:
        data = json.loads(done.stdout)
    except (ValueError, TypeError):
        return None
    rows = data.get("recommendations") if isinstance(data, dict) else data
    if not isinstance(rows, list) or not rows:
        return None
    names = []
    for row in rows[:limit]:
        if isinstance(row, dict):
            name = row.get("model") or row.get("name") or row.get("id")
            if name:
                names.append(str(name))
        elif isinstance(row, str):
            names.append(row)
    return "llmfit (second opinion): " + ", ".join(names) if names else None

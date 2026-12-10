"""Golden conversations: owner requests Nova must keep handling the same way, whatever changes. Each one names the
tools that must (or must never) be used and what the reply must look like. Every reply is also held to Nova's
standing style: no emoji, emoticons or *actions*. NOSA runs them nightly against the real local brain; self-coding
may not change them (tests/ is locked in the Vault)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FILE = Path(__file__).resolve().parents[1] / "golden" / "conversations.json"
_STYLE_BREAK = re.compile("[\U0001F300-\U0001FAFF☀-➿]|\\*[a-z][a-z ]{2,30}\\*")


@dataclass
class Golden:
    name: str
    said: str
    want_tools: list[str] = field(default_factory=list)
    never_tools: list[str] = field(default_factory=list)
    any_of: bool = False  # one of want_tools is enough
    reply_contains: list[str] = field(default_factory=list)
    max_words: int = 0


def load(path: Path = FILE) -> list[Golden]:
    return [Golden(**item) for item in json.loads(path.read_text(encoding="utf-8"))]


def judge(golden: Golden, used: list[str], reply: str) -> list[str]:
    """What went wrong ([] when the turn is golden). `used`: the tools the brain called, in order."""
    problems = []
    missing = [tool for tool in golden.want_tools if tool not in used]
    if golden.want_tools and (len(missing) == len(golden.want_tools) if golden.any_of else missing):
        problems.append(f"didn't use {' or '.join(missing) if golden.any_of else ', '.join(missing)}")
    problems += [f"must not use {tool}" for tool in golden.never_tools if tool in used]
    problems += [f"reply lacks {text!r}" for text in golden.reply_contains
                 if text.replace(",", "") not in reply.replace(",", "")]
    if golden.max_words and len(reply.split()) > golden.max_words:
        problems.append(f"reply has {len(reply.split())} words (most {golden.max_words})")
    if _STYLE_BREAK.search(reply):
        problems.append("reply breaks the no-emoji style")
    return problems


def run_live(goldens: list[Golden]) -> dict[str, list[str]]:  # pragma: no cover - needs Ollama
    """Each golden on a fresh local brain; returns name -> problems."""
    import tempfile
    import threading
    from unittest import mock

    import agent as agent_module
    from memory import Memory
    results: dict[str, list[str]] = {}
    for golden in goldens:
        used: list[str] = []
        real = agent_module.execute_tool

        def recording(name: str, *args: Any, **kwargs: Any) -> str:
            used.append(name)
            return real(name, *args, **kwargs)
        nova = agent_module.Agent(Memory(Path(tempfile.mkdtemp()) / "golden.sqlite3"))
        with mock.patch.object(agent_module, "execute_tool", recording):
            reply = nova.ask(golden.said, lambda *_: False, cancel=threading.Event())
        results[golden.name] = judge(golden, used, reply)
    return results


def main() -> int:  # pragma: no cover - `python -m tests.evals.golden`
    results = run_live(load())
    for name, problems in results.items():
        print(f"{'FAIL' if problems else 'ok  '} {name}" + "".join(f"\n     {item}" for item in problems))
    failed = sum(bool(problems) for problems in results.values())
    print(f"{len(results) - failed}/{len(results)} golden conversations held")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

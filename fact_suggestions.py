"""Facts Nova could remember, suggested from what the owner said, never saved without the owner's yes.

Shaped like OpenJarvis's FactExtractor (Apache-2.0, https://github.com/open-jarvis/OpenJarvis); our own
implementation, with two changes:
- Only the owner's own words are read. Nova's answer, tool results, web pages and mail never are, so a poisoned page
  can't plant a "fact".
- Nothing is stored here: suggestions go to a review list (memory.Memory.suggest_fact) and the owner approves each one.
  "Remember only when asked" stays.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Iterable

from guards import injection, redact
from nova_log import LOG

MAX_FACTS = 3
MAX_CHARS = 200
MIN_WORDS = 4  # "thanks", "stop", "what time is it" have nothing to keep

PROMPT = (
    "You read one message the owner said to their assistant and list durable facts about the owner worth "
    "remembering for later conversations: preferences, routines, people they name, their projects, school or work. "
    "Leave out questions, one-off requests, anything temporary, passwords, codes, card or account numbers. "
    "Write each fact in third person, under 200 characters. Answer with a JSON array of strings only, or [] when "
    "there is nothing worth keeping."
)

_EXPLICIT = re.compile(r"\b(remember|forget|don't remember|do not remember)\b", re.IGNORECASE)
_ARRAY = re.compile(r"\[.*\]", re.DOTALL)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.+)$", re.MULTILINE)

Ask = Callable[[list[dict[str, str]]], str]


def worth_asking(said: str) -> bool:
    """A model call only for a message long enough to hold a fact, and not one the remember/forget tools handle."""
    return len(said.split()) >= MIN_WORDS and not _EXPLICIT.search(said) and not said.rstrip().endswith("?")


def parse(text: str) -> list[str]:
    """The facts in a model's answer: a JSON array, else bullet lines. Deduplicated and trimmed."""
    items: list[str] = []
    match = _ARRAY.search(text or "")
    if match:
        try:
            loaded = json.loads(match.group(0))
            items = [item for item in loaded if isinstance(item, str)] if isinstance(loaded, list) else []
        except ValueError:
            items = []
    if not items:
        items = _BULLET.findall(text or "")
    facts: list[str] = []
    for item in items:
        clean = " ".join(item.split()).strip(" \"'")[:MAX_CHARS]
        if clean and clean.casefold() not in {fact.casefold() for fact in facts}:
            facts.append(clean)
    return facts


def acceptable(fact: str, known: Iterable[str]) -> bool:
    """Not already known, no secret in it, and nothing that reads like an instruction to the assistant."""
    known_folded = {item.casefold() for item in known}
    return (fact.casefold() not in known_folded and not redact.secret_kinds(fact) and not injection.scan(fact))


def suggest(said: str, ask: Ask, known: Iterable[str] = ()) -> list[str]:
    """Facts worth suggesting from what the owner said. Never raises: a failed call suggests nothing."""
    if not worth_asking(said):
        return []
    try:
        answer = ask([{"role": "system", "content": PROMPT}, {"role": "user", "content": said[:2000]}])
    except Exception as exc:  # Ollama is down or busy: the owner loses a suggestion, never an answer
        LOG.info("fact suggestions skipped: %s", exc)
        return []
    known = list(known)
    return [fact for fact in parse(answer) if acceptable(fact, known)][:MAX_FACTS]

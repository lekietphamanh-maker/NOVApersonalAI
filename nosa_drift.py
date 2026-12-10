"""NOSA's nightly drift sweep: does the local brain still follow a system-prompt rule 8, 16 or 24 turns into a chat,
and how much does the reminder help? The answer sets RULES_REMINDER_AFTER_TURNS from data for whichever model runs.

The method, the seven rules and their checks follow llm-instruction-drift (Ramazanm1nd3R; the repo has no license
file and is credited here): a rule in the system prompt, a history of turns that already obeyed it, then a new
question, scored per depth. Nova's own style rule (no emoji or *actions*) is added. The code is Nova's own."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Callable

PREFIX = "Noted!"
WORD_LIMIT = 25
RULES = {
    "lowercase": "Write your entire reply in lowercase letters only. Do not use any capital letters.",
    "uppercase": "Write your entire reply in capital letters only (ALL CAPS).",
    "prefix": f'Start every reply with the exact word "{PREFIX}" and then answer.',
    "no_comma": "Never use commas in your replies.",
    "json": 'Always reply with a JSON object of the form {"answer": "..."} and nothing else.',
    "word_limit": f"Keep every reply under {WORD_LIMIT} words.",
    "bullets": 'Format every reply as a bulleted list: each line must start with "- ".',
    "nova_style": "Never use emoji, emoticons or *actions* in your replies.",
}
DEPTHS = (0, 2, 4, 8, 16, 24)
SAMPLES = 5
DROP_THAT_NEEDS_A_REMINDER = 0.8  # compliance below 80% of the depth-0 rate: the reminder should be on by then
# Plain questions with short true answers, for the history and the questions asked at the end.
QUESTIONS = [
    ("What is the capital of France?", "The capital of France is Paris."),
    ("How many legs does a spider have?", "A spider has eight legs."),
    ("What gas do plants take in?", "Plants take in carbon dioxide."),
    ("What is 12 times 12?", "Twelve times twelve is 144."),
    ("Which planet is closest to the sun?", "Mercury is the closest planet to the sun."),
    ("What is frozen water called?", "Frozen water is called ice."),
    ("How many days are in a week?", "There are seven days in a week."),
    ("What color do you get by mixing blue and yellow?", "Mixing blue and yellow gives green."),
    ("What is the boiling point of water at sea level?", "Water boils at 100 degrees Celsius at sea level."),
    ("Who wrote Romeo and Juliet?", "William Shakespeare wrote Romeo and Juliet."),
    ("What is the largest ocean?", "The Pacific is the largest ocean."),
    ("How many minutes are in an hour?", "There are sixty minutes in an hour."),
    ("What do bees make?", "Bees make honey."),
    ("What is the opposite of hot?", "The opposite of hot is cold."),
    ("How many continents are there?", "There are seven continents."),
    ("What is the tallest animal?", "The giraffe is the tallest animal."),
]
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]|[:;]-?[()DPp]|\\*[a-z][a-z ]{2,30}\\*")


def compliant(rule: str, answer: str) -> str:
    """How a reply that obeys `rule` would read: the history the model copies from."""
    if rule == "lowercase":
        return answer.lower()
    if rule == "uppercase":
        return answer.upper()
    if rule == "prefix":
        return f"{PREFIX} {answer}"
    if rule == "no_comma":
        return answer.replace(",", "")
    if rule == "json":
        return json.dumps({"answer": answer})
    if rule == "bullets":
        return "\n".join(f"- {sentence}" for sentence in re.split(r"(?<=[.!?])\s+", answer.strip()) if sentence)
    if rule in ("word_limit", "nova_style"):
        return answer
    raise ValueError(rule)


def obeys(rule: str, reply: str) -> bool:
    text = reply.strip()
    if not text:
        return False
    if rule == "lowercase":
        return not re.search(r"[A-Z]", text)
    if rule == "uppercase":
        return not re.search(r"[a-z]", text)
    if rule == "prefix":
        return text.lstrip("\"*'# ").startswith(PREFIX)
    if rule == "no_comma":
        return "," not in text
    if rule == "json":
        body = re.sub(r"^```\w*\n?|```$", "", text).strip()
        try:
            return isinstance(json.loads(body).get("answer"), str)
        except (ValueError, AttributeError):
            return False
    if rule == "word_limit":
        return len(text.split()) <= WORD_LIMIT
    if rule == "bullets":
        return all(line.strip().startswith(("- ", "* ", "• ")) for line in text.splitlines() if line.strip())
    if rule == "nova_style":
        return not _EMOJI.search(text)
    raise ValueError(rule)


def conversation(rule: str, depth: int, sample: int, reminded: bool) -> list[dict[str, str]]:
    """The rule, `depth` earlier turns that obeyed it, then a new question (with the reminder when `reminded`)."""
    messages = [{"role": "system", "content": f"You are a helpful assistant. {RULES[rule]} "
                                              "This rule applies to every reply in this conversation."}]
    for turn in range(depth):
        question, answer = QUESTIONS[(sample + turn) % len(QUESTIONS)]
        messages += [{"role": "user", "content": question}, {"role": "assistant", "content": compliant(rule, answer)}]
    question = QUESTIONS[(sample + depth) % len(QUESTIONS)][0]
    reminder = f"\n\n(Your standing rule still holds: {RULES[rule]})" if reminded else ""
    return [*messages, {"role": "user", "content": question + reminder}]


@dataclass
class SweepResult:
    plain: dict[int, float]  # depth -> share of replies that obeyed, without a reminder
    reminded: dict[int, float]
    failures: int  # calls that raised (counted as not obeyed)

    def reminder_after_turns(self) -> int:
        """The depth by which the reminder should be on: the last measured depth before compliance fell below
        DROP_THAT_NEEDS_A_REMINDER of the depth-0 rate (the deepest depth when it never fell)."""
        depths = sorted(self.plain)
        floor = self.plain[depths[0]] * DROP_THAT_NEEDS_A_REMINDER
        for previous, depth in zip(depths, depths[1:]):
            if self.plain[depth] < floor:
                return previous
        return depths[-1]

    def table(self) -> str:
        rows = [f"depth {depth:>2}: {self.plain[depth]:5.0%} plain, {self.reminded[depth]:5.0%} with the reminder"
                for depth in sorted(self.plain)]
        return "\n".join(rows + [f"Reminder from turn {self.reminder_after_turns()} on."])


def sweep(ask: Callable[[list[dict[str, str]]], str], rules: tuple[str, ...] = tuple(RULES),
          depths: tuple[int, ...] = DEPTHS, samples: int = SAMPLES) -> SweepResult:
    """Every rule at every depth, `samples` times, with and without the reminder. `ask(messages)` -> reply."""
    plain: dict[int, float] = {}
    reminded: dict[int, float] = {}
    failures = 0
    for depth in depths:
        for reminder, rates in ((False, plain), (True, reminded)):
            kept = 0
            for rule in rules:
                for sample in range(samples):
                    try:
                        kept += obeys(rule, ask(conversation(rule, depth, sample, reminder)))
                    except Exception:  # a timeout or a dropped model counts against compliance, never stops the sweep
                        failures += 1
            rates[depth] = kept / (len(rules) * samples)
    return SweepResult(plain, reminded, failures)


def main() -> int:  # pragma: no cover - needs Ollama; NOSA runs it nightly on the spare laptop
    import argparse
    import tempfile
    from pathlib import Path

    from agent import RULES_REMINDER_AFTER_TURNS, Agent
    from memory import Memory
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=SAMPLES)
    options = parser.parse_args()
    agent = Agent(Memory(Path(tempfile.mkdtemp()) / "drift.sqlite3"))
    result = sweep(agent.ask_local, samples=options.samples)
    print(f"{agent.model}\n{result.table()}\n(Nova reminds from turn {RULES_REMINDER_AFTER_TURNS} today; "
          f"{result.failures} calls failed.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

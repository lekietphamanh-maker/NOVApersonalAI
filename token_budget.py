"""A token budget for a turn — the idea borrowed from mercury-agent. The local model's context window is small, so
Nova keeps the prompt within a budget of tokens rather than guessing with characters. estimate() is a cheap
approximation (no tokenizer needed); trim_messages() drops the oldest messages until the turn fits, always keeping the
newest (the request). Used to size history and to record a turn's token cost.
"""
from __future__ import annotations

from typing import Any

CHARS_PER_TOKEN = 3.6  # a rough average across English and code; good enough to stay off the context ceiling
RESERVE = 512          # leave room for the system prompt's clock block and the model's own answer


def estimate(text: str) -> int:
    """About how many tokens this text costs the local model."""
    return int(len(str(text or "")) / CHARS_PER_TOKEN) + 1


def estimate_messages(messages: list[dict[str, Any]]) -> int:
    return sum(estimate(str(message.get("content") or "")) + 4 for message in messages)  # +4 for role framing


def budget_for(num_ctx: int, prompt_tokens: int) -> int:
    """How many tokens the history may use: the context window, less the system prompt and a reserve for the reply."""
    return max(256, num_ctx - prompt_tokens - RESERVE)


def trim_messages(messages: list[dict[str, Any]], budget: int) -> list[dict[str, Any]]:
    """The newest messages that fit in the budget, keeping their order and never dropping the last one (the request)."""
    kept: list[dict[str, Any]] = []
    used = 0
    for message in reversed(messages):
        cost = estimate(str(message.get("content") or "")) + 4
        if kept and used + cost > budget:
            break
        kept.append(message)
        used += cost
    kept.reverse()
    return kept

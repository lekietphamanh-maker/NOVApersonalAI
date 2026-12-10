"""One record per answer in requests.jsonl: who answered and why, how long it took, tokens in and out, what it cost.

Cost is in US dollars and is counted only when the owner's own Anthropic API key paid for the call. Answers from this PC,
the Claude plan (the subscription) and free brains cost 0. For any other provider the price isn't known, so the cost is
left empty rather than guessed. Watts stay empty until a power reading exists (S8 energy).
Shape follows OpenJarvis's per-call telemetry (Apache-2.0); this is our own implementation.
"""
from __future__ import annotations

from typing import Any

# US dollars per million tokens: (input, output, cache read). Cache writes (5 minutes) cost 1.25 × input.
PRICES: dict[str, tuple[float, float, float | None]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, None),
    "claude-opus-5": (5.00, 25.00, None),
    "claude-sonnet-5": (2.00, 10.00, None),
    "claude-opus-4-8": (5.00, 25.00, None),
}
CACHE_WRITE_FACTOR = 1.25
MILLION = 1_000_000
FREE_BILLING = ("local", "plan", "free")

USAGE_FIELDS = (("input_tokens", "cloud_in"), ("output_tokens", "cloud_out"),
                ("cache_read_input_tokens", "cloud_cache_read"), ("cache_creation_input_tokens", "cloud_cache_write"))


def _field(source: Any, name: str) -> Any:
    return source.get(name) if isinstance(source, dict) else getattr(source, name, None)


def add_usage(stats: dict[str, Any], response: Any) -> None:
    """Adds one cloud response's token counts to this turn's stats (a turn can take several calls: tool rounds)."""
    usage = _field(response, "usage")
    if usage is None:
        return
    for source_name, stats_name in USAGE_FIELDS:
        count = _field(usage, source_name)
        if isinstance(count, int) and count >= 0:
            stats[stats_name] = stats.get(stats_name, 0) + count
    model = _field(response, "model")
    if isinstance(model, str) and model:
        stats["cloud_model"] = model  # the model that served it: a refusal fallback can differ from the one asked


def cost_usd(stats: dict[str, Any], billing: str) -> float | None:
    """What this turn cost the owner, or None when it can't be known."""
    if billing in FREE_BILLING:
        return 0.0
    if billing != "api_key":
        return None
    prices = PRICES.get(str(stats.get("cloud_model", "")))
    if prices is None:
        return None
    price_in, price_out, price_cache_read = prices
    cache_read = stats.get("cloud_cache_read", 0)
    if cache_read and price_cache_read is None:
        return None
    total = (stats.get("cloud_in", 0) * price_in + stats.get("cloud_out", 0) * price_out
             + cache_read * (price_cache_read or 0.0)
             + stats.get("cloud_cache_write", 0) * price_in * CACHE_WRITE_FACTOR) / MILLION
    return round(total, 6)


def tokens(stats: dict[str, Any]) -> tuple[int | None, int | None]:
    """Tokens in and out: the cloud's count when the answer came from there, else Ollama's."""
    if "cloud_in" in stats or "cloud_out" in stats:
        return (stats.get("cloud_in", 0) + stats.get("cloud_cache_read", 0) + stats.get("cloud_cache_write", 0),
                stats.get("cloud_out", 0))
    return stats.get("prompt_eval_count"), stats.get("eval_count")


def request_record(*, time: str, brain: str, why: str, billing: str, latency_ms: int,
                   stats: dict[str, Any], watts: float | None = None) -> dict[str, Any]:
    tokens_in, tokens_out = tokens(stats)
    return {"time": time, "brain": brain, "why": why, "billing": billing, "latency_ms": latency_ms,
            "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": cost_usd(stats, billing), "watts": watts,
            **stats}

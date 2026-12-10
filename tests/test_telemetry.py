from types import SimpleNamespace

import telemetry


def claude_response(model: str, **usage: int) -> SimpleNamespace:
    return SimpleNamespace(model=model, usage=SimpleNamespace(**usage))


def test_tool_rounds_add_up_and_the_serving_model_is_kept() -> None:
    stats: dict = {}
    telemetry.add_usage(stats, claude_response("claude-sonnet-5-5", input_tokens=1000, output_tokens=200))
    telemetry.add_usage(stats, claude_response("claude-sonnet-5-5", input_tokens=1500, output_tokens=100))
    assert stats == {"cloud_in": 2500, "cloud_out": 300, "cloud_model": "claude-sonnet-5-5"}


def test_api_key_answer_is_priced_from_the_table() -> None:
    stats = {"cloud_model": "claude-opus-5-5", "cloud_in": 1_000_000, "cloud_out": 100_000}
    assert telemetry.cost_usd(stats, "api_key") == 4.0 + 2.0


def test_cache_reads_and_writes_are_priced() -> None:
    stats = {"cloud_model": "claude-sonnet-5-5", "cloud_cache_read": 1_000_000, "cloud_cache_write": 1_000_000}
    assert telemetry.cost_usd(stats, "api_key") == 0.10 + 2.00 * 1.25


def test_free_plan_and_local_answers_cost_nothing() -> None:
    for billing in ("local", "plan", "free"):
        assert telemetry.cost_usd({"cloud_in": 5000}, billing) == 0.0


def test_unknown_price_stays_empty_rather_than_guessed() -> None:
    assert telemetry.cost_usd({"cloud_model": "gpt-9", "cloud_in": 10}, "api_key") is None
    assert telemetry.cost_usd({"cloud_in": 10}, "provider") is None
    assert telemetry.cost_usd({"cloud_model": "claude-haiku-5-5", "cloud_cache_read": 10}, "api_key") is None


def test_local_answer_uses_ollama_counts() -> None:
    record = telemetry.request_record(time="t", brain="Gemma", why="offline", billing="local", latency_ms=900,
                                      stats={"prompt_eval_count": 812, "eval_count": 64})
    assert (record["tokens_in"], record["tokens_out"], record["cost_usd"], record["watts"]) == (812, 64, 0.0, None)
    assert record["brain"] == "Gemma" and record["latency_ms"] == 900


def test_response_without_usage_changes_nothing() -> None:
    stats: dict = {}
    telemetry.add_usage(stats, SimpleNamespace(content=[]))
    telemetry.add_usage(stats, {"usage": {"input_tokens": "lots"}})
    assert stats == {}

"""Trading lab: paper trading only. The arithmetic is tested exactly (the day-trader skill's worked example:
a $5,000 account with a $50 max loss takes 8 shares at $364.18, costing $2,913.44 and losing $46.88 at the
stop), the network is faked, and there is no live-order code path anywhere to test for."""
from __future__ import annotations

import unittest
import urllib.error
from typing import Any

import trading


def bars(closes: list[float]) -> list[dict[str, Any]]:
    """Daily bars from closes: highs a touch above, lows a touch below, opens a touch under the close."""
    return [{"date": f"2026-01-{day + 1:02d}", "open": close - 0.2, "high": close + 0.5,
             "low": close - 0.5, "close": close, "volume": 1000} for day, close in enumerate(closes)]


def chart_json(closes: list[float]) -> dict[str, Any]:
    series = bars(closes)
    return {"chart": {"result": [{"timestamp": [1_700_000_000 + day * 86400 for day in range(len(series))],
                                  "indicators": {"quote": [{"open": [bar["open"] for bar in series],
                                                           "high": [bar["high"] for bar in series],
                                                           "low": [bar["low"] for bar in series],
                                                           "close": [bar["close"] for bar in series],
                                                           "volume": [bar["volume"] for bar in series]}]}}]}}


BREAKOUT = [100 + i * 0.5 for i in range(20)] + [110.0] * 9 + [112.0]  # a close above the 20-day high
NEWS_JSON = {"news": [{"title": "Apple unveils a new chip", "publisher": "Reuters",
                       "providerPublishTime": 1_763_000_000, "link": "https://example.com/apple-chip"}]}


def fake_fetch(url: str) -> Any:
    if "v8/finance/chart" in url and "AAPL" in url:
        return chart_json(BREAKOUT)
    if "v1/finance/search" in url:
        return NEWS_JSON
    raise urllib.error.URLError("no network in tests")


def offline_fetch(url: str) -> Any:
    raise urllib.error.URLError("no network in tests")


class SymbolTests(unittest.TestCase):
    def test_clean_symbol(self) -> None:
        self.assertEqual(trading.clean_symbol("aapl"), "AAPL")
        self.assertEqual(trading.clean_symbol(" BRK-B "), "BRK-B")
        self.assertEqual(trading.clean_symbol("^GSPC"), "^GSPC")
        self.assertIsNone(trading.clean_symbol(""))
        self.assertIsNone(trading.clean_symbol("AAPL; DROP TABLE"))

    def test_resolve_symbol_maps_company_names(self) -> None:
        # Keith typed "coca-cola" and got a 404 for COCA-COLA; a name must resolve to its ticker.
        self.assertEqual(trading.resolve_symbol("coca-cola"), "KO")
        self.assertEqual(trading.resolve_symbol("Coca-Cola"), "KO")
        self.assertEqual(trading.resolve_symbol("coca cola"), "KO")
        self.assertEqual(trading.resolve_symbol("apple"), "AAPL")
        self.assertEqual(trading.resolve_symbol("tesla"), "TSLA")
        self.assertEqual(trading.resolve_symbol("berkshire hathaway"), "BRK-B")
        self.assertEqual(trading.resolve_symbol("mcdonald's"), "MCD")

    def test_resolve_symbol_still_takes_tickers(self) -> None:
        self.assertEqual(trading.resolve_symbol("aapl"), "AAPL")
        self.assertEqual(trading.resolve_symbol(" BRK-B "), "BRK-B")
        self.assertIsNone(trading.resolve_symbol(""))
        self.assertIsNone(trading.resolve_symbol("not a company xyz"))
        self.assertIsNone(trading.clean_symbol("waytoolongticker"))


class MathTests(unittest.TestCase):
    def test_position_size_matches_the_originals_worked_example(self) -> None:
        sizing, problem = trading.position_size(5000, 50, 364.18, 358.32)
        self.assertEqual(problem, "")
        self.assertEqual(sizing["shares"], 8)
        self.assertAlmostEqual(sizing["cost"], 2913.44, places=2)
        self.assertAlmostEqual(sizing["loss_at_stop"], 46.88, places=2)

    def test_position_size_needs_a_stop_below_the_entry(self) -> None:
        sizing, problem = trading.position_size(5000, 50, 100, 100)
        self.assertIsNone(sizing)
        self.assertIn("stop has to sit below the entry", problem)
        sizing, problem = trading.position_size(0, 50, 100, 90)
        self.assertIsNone(sizing)

    def test_entry_exit_on_a_breakout(self) -> None:
        plan, problem = trading.entry_exit(bars(BREAKOUT))
        self.assertEqual(problem, "")
        self.assertTrue(plan["triggered"])
        self.assertAlmostEqual(plan["entry"], 112.0)
        self.assertAlmostEqual(plan["stop"], 107.25)   # midpoint of the 110.50 high and the 104.00 low
        self.assertAlmostEqual(plan["target"], 116.75)  # 1R above the entry

    def test_entry_exit_waits_when_nothing_triggered(self) -> None:
        plan, _ = trading.entry_exit(bars([100 + i * 0.5 for i in range(20)] + [110.0] * 9 + [109.0]))
        self.assertFalse(plan["triggered"])
        self.assertAlmostEqual(plan["entry"], 110.5)   # the trigger price: a close above the range
        self.assertAlmostEqual(plan["target"], 113.75)

    def test_rsi(self) -> None:
        self.assertEqual(trading.rsi(bars([100.0] * 20)), 50.0)          # flat: no gains, no losses
        self.assertEqual(trading.rsi(bars([100.0 + i for i in range(20)])), 100.0)  # only up
        self.assertIsNone(trading.rsi(bars([100.0] * 5)))                # too few bars

    def test_time_machine_flat_stock_never_hits_either_side(self) -> None:
        odds, problem = trading.time_machine_odds(bars([100.0] * 40), 100, 95, 105)
        self.assertEqual(problem, "")
        self.assertEqual(odds["fired"], 0)
        self.assertEqual((odds["target_pct"], odds["stop_pct"], odds["open_pct"]), (0.0, 0.0, 100.0))

    def test_time_machine_is_deterministic_and_sums_to_100(self) -> None:
        series = bars([100 * 1.01 ** i for i in range(40)])  # up 1% a day
        first, _ = trading.time_machine_odds(series, 100, 98, 102)
        second, _ = trading.time_machine_odds(series, 100, 98, 102)
        self.assertEqual(first, second)  # same seed, same numbers
        self.assertAlmostEqual(first["target_pct"] + first["stop_pct"] + first["open_pct"], 100.0)
        self.assertEqual(first["target_pct"], 100.0)  # a steady climb hits the target first
        self.assertEqual(first["fired"], 15)
        self.assertEqual(first["past_target"] + first["past_stop"] + first["past_open"], first["fired"])


def any_chart_fetch(url: str) -> Any:
    """Any v8 chart request returns the breakout series, whatever the symbol — for name resolution."""
    if "v8/finance/chart" in url:
        return chart_json(BREAKOUT)
    raise urllib.error.URLError("no network in tests")


def not_found_fetch(url: str) -> Any:
    """Yahoo Finance answers 404 for the chart — an unknown symbol."""
    if "v8/finance/chart" in url:
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    raise urllib.error.URLError("no network in tests")


class DeskTests(unittest.TestCase):
    def test_unknown_action_says_what_exists(self) -> None:
        desk = trading.TradingDesk(fake_fetch)
        answer = desk.act("buy", {})
        self.assertFalse(answer["ok"])
        self.assertIn("scan", answer["error"])

    def test_scan_finds_the_breakout(self) -> None:
        desk = trading.TradingDesk(fake_fetch)
        answer = desk.act("scan", {"symbol": "AAPL"})
        self.assertTrue(answer["ok"])
        self.assertIn("AAPL $112.00", answer["lines"][0])
        self.assertIn("Breakout", answer["lines"][0])

    def test_scan_with_no_network_says_so_per_symbol(self) -> None:
        desk = trading.TradingDesk(offline_fetch)
        answer = desk.act("scan", {"symbol": "AAPL"})
        self.assertTrue(answer["ok"])  # a scan reports each symbol's failure rather than dying
        self.assertIn("Couldn't reach Yahoo Finance", answer["lines"][0])

    def test_entry_news_and_odds_from_fake_data(self) -> None:
        desk = trading.TradingDesk(fake_fetch)
        entry = desk.act("entry", {"symbol": "AAPL"})
        self.assertTrue(entry["ok"])
        self.assertIn("Triggered", entry["lines"][1])
        news = desk.act("news", {"symbol": "AAPL"})
        self.assertTrue(news["ok"])
        self.assertIn("Apple unveils a new chip", [item["title"] for item in news["items"]])
        self.assertIn("House Clerk", [item["source"] for item in news["items"]])
        self.assertTrue(all(item["when"] for item in news["items"][:-1]))  # Yahoo's providerPublishTime
        odds = desk.act("odds", {"symbol": "AAPL"})
        self.assertTrue(odds["ok"])
        self.assertIn("10,000 replays", odds["lines"][1])
        self.assertIn("not a prediction", " ".join(odds["lines"]))

    def test_entry_with_no_network_is_a_clear_error(self) -> None:
        desk = trading.TradingDesk(offline_fetch)
        answer = desk.act("entry", {"symbol": "AAPL"})
        self.assertFalse(answer["ok"])
        self.assertIn("Couldn't reach Yahoo Finance", answer["error"])

    def test_budget_sizes_the_breakout_plan(self) -> None:
        desk = trading.TradingDesk(fake_fetch)
        answer = desk.act("budget", {"symbol": "AAPL", "account": 5000})
        self.assertTrue(answer["ok"])
        self.assertIn("10 shares at $112.00 = $1,120.00.", answer["lines"])
        self.assertIn("A fill at the stop loses $47.50.", answer["lines"])
        self.assertIn("places nothing", " ".join(answer["lines"]))

    def test_risk_pass_and_block(self) -> None:
        desk = trading.TradingDesk(fake_fetch)
        passing = desk.act("risk", {"entry": 364.18, "stop": 358.32, "account": 5000, "shares": 8})
        self.assertIn("PASS", " ".join(passing["lines"]))
        blocked = desk.act("risk", {"entry": 364.18, "stop": 358.32, "account": 5000, "shares": 9})
        self.assertIn("BLOCK", " ".join(blocked["lines"]))
        self.assertIn("over the $50.00 limit", " ".join(blocked["lines"]))

    def test_orders_are_checked_together_as_if_each_pass_had_filled(self) -> None:
        # Each order is fine alone; together they run out of cash, then past the daily loss limit.
        orders = [{"symbol": "AAA", "shares": 30, "entry": 100.0, "stop": 98.5},
                  {"symbol": "BBB", "shares": 10, "entry": 100.0, "stop": 96.0},
                  {"symbol": "CCC", "shares": 10, "entry": 100.0, "stop": 96.0},
                  {"symbol": "DDD", "shares": 1, "entry": 10.0, "stop": 9.0}]
        verdicts = trading.check_orders(5000, orders)
        self.assertEqual([v["verdict"] for v in verdicts], ["PASS", "PASS", "BLOCK", "PASS"])
        self.assertIn("cash", " ".join(verdicts[2]["reasons"]))
        self.assertEqual(verdicts[3]["reasons"], [])

    def test_every_risk_rule_says_why_it_blocks(self) -> None:
        cases = [({"symbol": "A", "shares": 5, "entry": 100.0, "stop": 101.0}, "stop has to sit below the entry"),
                 ({"symbol": "A", "shares": 20, "entry": 100.0, "stop": 95.0}, "over the $50.00 limit"),
                 ({"symbol": "A", "shares": 40, "entry": 100.0, "stop": 99.0}, "over 75% of the account"),
                 ({"symbol": "A", "shares": 5, "entry": 100.0, "stop": 95.0, "target": 102.0}, "reward:risk"),
                 ({"symbol": "A", "shares": 0, "entry": 100.0, "stop": 95.0}, "whole number of shares"),
                 ({"symbol": "A", "shares": 1001, "entry": 1.0, "stop": 0.99}, "1000-share order cap")]
        for order, reason in cases:
            with self.subTest(reason=reason):
                verdict = trading.check_orders(5000, [order])[0]
                self.assertEqual(verdict["verdict"], "BLOCK")
                self.assertIn(reason, " ".join(verdict["reasons"]))

    def test_a_symbol_twice_and_a_fourth_trade_are_blocked(self) -> None:
        small = {"shares": 1, "entry": 10.0, "stop": 9.5}
        verdicts = trading.check_orders(5000, [{"symbol": s, **small} for s in ("A", "A", "B", "C", "D")])
        self.assertEqual([v["verdict"] for v in verdicts], ["PASS", "BLOCK", "PASS", "PASS", "BLOCK"])
        self.assertIn("already in this batch", verdicts[1]["reasons"][0])
        self.assertIn("3 trades a day", verdicts[4]["reasons"][0])

    def test_risk_checks_a_batch_of_orders_from_their_own_plans(self) -> None:
        desk = trading.TradingDesk(any_chart_fetch)
        answer = desk.act("risk", {"orders": "AAPL 10, MSFT 30", "account": 5000})
        self.assertTrue(answer["ok"])
        text = " ".join(answer["lines"])
        self.assertIn("AAPL 10 shares: PASS", text)
        self.assertIn("MSFT 30 shares: BLOCK", text)
        self.assertIn("places nothing", text)

    def test_exit_from_numbers_needs_no_network(self) -> None:
        desk = trading.TradingDesk(offline_fetch)
        answer = desk.act("exit", {"entry": 100, "stop": 95, "target": 105})
        self.assertTrue(answer["ok"])
        self.assertIn("Entry $100.00 · stop $95.00 · target $105.00.", answer["lines"][0])

    def test_answer_is_plain_text_for_nova(self) -> None:
        desk = trading.TradingDesk(fake_fetch)
        text = desk.answer("scan", {"symbol": "AAPL"})
        self.assertIn("Scan", text)
        self.assertIn("AAPL $112.00", text)
        offline = trading.TradingDesk(offline_fetch).answer("entry", {"symbol": "AAPL"})
        self.assertIn("Couldn't reach Yahoo Finance", offline)

    def test_scan_resolves_company_names(self) -> None:
        desk = trading.TradingDesk(any_chart_fetch)
        answer = desk.act("scan", {"symbol": "coca-cola"})
        self.assertTrue(answer["ok"])
        self.assertIn("KO $112.00", answer["lines"][0])

    def test_scan_unknown_symbol_names_a_ticker_to_try(self) -> None:
        desk = trading.TradingDesk(not_found_fetch)
        answer = desk.act("scan", {"symbol": "ZZZZ"})
        self.assertTrue(answer["ok"])
        self.assertIn("No such symbol as ZZZZ", answer["lines"][0])
        self.assertIn("try a ticker like AAPL", answer["lines"][0])

    def test_chart_action_returns_recent_closes(self) -> None:
        desk = trading.TradingDesk(any_chart_fetch)
        answer = desk.act("chart", {"symbol": "coca-cola"})
        self.assertTrue(answer["ok"])
        self.assertEqual(answer["symbol"], "KO")
        self.assertEqual(len(answer["points"]), 30)
        self.assertEqual(answer["points"][-1]["close"], 112.0)
        self.assertEqual(answer["last"], 112.0)
        self.assertIn("KO last $112.00", answer["lines"][0])

    def test_chart_action_with_no_network_says_so(self) -> None:
        desk = trading.TradingDesk(offline_fetch)
        answer = desk.act("chart", {"symbol": "AAPL"})
        self.assertFalse(answer["ok"])
        self.assertIn("Couldn't reach Yahoo Finance", answer["error"])

    def test_chart_action_with_unknown_symbol_names_a_ticker_to_try(self) -> None:
        desk = trading.TradingDesk(not_found_fetch)
        answer = desk.act("chart", {"symbol": "ZZZZ"})
        self.assertFalse(answer["ok"])
        self.assertIn("No such symbol as ZZZZ", answer["error"])
        self.assertIn("Coca-Cola", answer["error"])

    def test_there_is_no_live_order_code_path(self) -> None:
        desk = trading.TradingDesk(fake_fetch)
        for name in ("place_order", "buy", "sell", "broker", "place", "execute_order"):
            self.assertFalse(hasattr(desk, name), name)


if __name__ == "__main__":
    unittest.main()

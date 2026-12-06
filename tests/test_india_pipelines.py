import datetime
import json
import unittest

from _load import load

scan = load("trader-scanner", "scan")
entry = load("trader-entry", "entry")
alerts = load("trader-alerts", "alerts")
news = load("trader-news", "news")
tm = load("trader-timemachine", "timemachine")
exit_plan = load("trader-exit", "exit")
budget = load("trader-budget", "size")
risk = load("trader-risk", "check")


class IndiaPipelines(unittest.TestCase):
    def test_scanner_builds_only_nse_eq_symbols_and_uses_yahoo_ns(self):
        source = ("Symbol,Series,Security Name,Band,Remarks\n"
                  "RELIANCE,EQ,RELIANCE INDUSTRIES LIMITED,5,-\n"
                  "NIFTYBEES,EQ,NIPPON INDIA ETF NIFTY 50 BEES,5,-\n"
                  "ABC,BE,ABC LIMITED,5,-\n")
        kept, counts, _ = scan.build_universe(source)
        self.assertEqual(kept, [("RELIANCE", "RELIANCE INDUSTRIES LIMITED")])
        self.assertEqual(counts["fund or ETF"], 1)
        self.assertEqual(scan.chart_path("RELIANCE", "1d", "5m"),
                         "/v8/finance/chart/RELIANCE.NS?range=1d&interval=5m")

    def test_entry_times_are_ist_and_reject_bse_symbol(self):
        self.assertEqual(entry.parse_now("2026-12-04 09:15"), datetime.datetime(2026, 12, 4, 3, 45))
        self.assertEqual(entry.yahoo_symbol("RELIANCE"), "RELIANCE.NS")
        with self.assertRaises(entry.EntryError):
            entry.get_chart("RELIANCE.BO", "5m", offline="not-a-file")

    def test_entry_triggers_only_after_completed_ist_bar_closes_above_range(self):
        def epoch(hour, minute):
            return int(datetime.datetime(
                2026, 12, 4, hour, minute, tzinfo=datetime.timezone.utc
            ).timestamp())

        bars = [
            {"t": epoch(3, 45), "o": 99, "h": 101, "l": 98, "c": 100, "v": 100},
            {"t": epoch(3, 50), "o": 100, "h": 102, "l": 99, "c": 101, "v": 100},
            {"t": epoch(3, 55), "o": 101, "h": 103, "l": 100, "c": 102, "v": 100},
            {"t": epoch(4, 0), "o": 102, "h": 103, "l": 101, "c": 102, "v": 100},
            {"t": epoch(4, 5), "o": 102, "h": 103, "l": 101, "c": 102, "v": 100},
            {"t": epoch(4, 10), "o": 102, "h": 105, "l": 101, "c": 104, "v": 120},
        ]
        result = entry.evaluate(
            {"symbol": "RELIANCE", "bars": bars, "data_time": epoch(4, 16)},
            datetime.datetime(2026, 12, 4, 4, 16),
        )
        self.assertEqual(result["status"], "triggered")
        self.assertEqual(result["opening_range"]["high"], 103)
        self.assertEqual(result["trigger"]["close_time"], "09:45")

    def test_alert_clock_uses_nse_market_hours_and_holiday(self):
        before_open = alerts.market_status(datetime.datetime(2026, 12, 4, 3, 44))
        self.assertEqual((before_open["opens"], before_open["closes"]), ("09:15", "15:30"))
        self.assertFalse(before_open["open"])
        holiday = alerts.market_status(datetime.datetime(2026, 1, 26, 4))
        self.assertFalse(holiday["open"])
        self.assertIn("Republic Day", holiday["reason"])

    def test_risk_default_entry_window_uses_ist(self):
        reasons, _ = risk.window_check(
            datetime.datetime(2026, 12, 4, 9, 35), risk.DEFAULTS,
        )
        self.assertTrue(any("no new entries before 09:45 IST" in reason for reason in reasons))

    def test_stop_alert_rings_once_for_inr_price(self):
        now = datetime.datetime(2026, 12, 4, 4, 30)
        status = alerts.market_status(now)
        rules = [{"id": "reliance-stop", "type": "stop", "symbol": "RELIANCE", "price": 2480}]
        quotes = {"RELIANCE": {"price": 2480, "prev_close": 2500}}
        rings, state = alerts.evaluate(rules, quotes, status, {}, now)
        self.assertEqual(len(rings), 1)
        self.assertIn("₹2480.00", rings[0]["message"])
        self.assertEqual(alerts.evaluate(rules, quotes, status, state, now)[0], [])

    def test_plan_alert_uses_nse_flat_by_default(self):
        rules = alerts.rules_from_plan({"symbol": "RELIANCE", "stop": 2480, "target": 2540})
        self.assertEqual(rules[-1]["at"], "15:25")

    def test_news_and_time_machine_generate_yahoo_nse_urls(self):
        self.assertIn("region=IN&lang=en-IN", news.YAHOO)
        self.assertEqual(news.yahoo_symbol("RELIANCE"), "RELIANCE.NS")
        self.assertTrue(tm.chart_url("RELIANCE").endswith(
            "/v8/finance/chart/RELIANCE.NS?range=60d&interval=5m"))
        self.assertEqual(tm.parse_now("2026-12-04 09:15"), datetime.datetime(2026, 12, 4, 3, 45))

    def test_nse_filing_time_is_ist_and_official_link_is_preserved(self):
        items = news.parse_nse_announcements([{
            "seq_id": "106875584",
            "symbol": "RELIANCE",
            "an_dt": "01-Dec-2026 16:23:50",
            "attchmntText": "Corporate filing",
            "attchmntFile": "https://nsearchives.nseindia.in/corporate/example.pdf",
        }], "RELIANCE")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["source"], "NSE")
        self.assertEqual(news.to_ist(items[0]["time"]).strftime("%H:%M:%S"), "16:23:50")
        self.assertTrue(items[0]["link"].endswith("example.pdf"))

    def test_exit_plan_uses_rupees_and_validates_long_risk(self):
        result = exit_plan.compute(
            2500, "or_mid", None, "r", 2, or_high=2490, or_low=2470,
        )
        self.assertEqual((result["stop"], result["target"], result["risk"]), (2480, 2540, 20))
        self.assertEqual(result["reward_risk"], 2)
        with self.assertRaises(exit_plan.PlanError):
            exit_plan.compute(2500, "price", 2500, "r", 2)

    def test_time_machine_counts_same_bar_stop_and_target_as_stop(self):
        pool = [[(1, 1.2, 0.8, 1.0)] for _ in range(3)]
        result = tm.simulate(pool, 100, 90, 110, 0, 2, replays=20, seed=7, window=0)
        self.assertEqual(result["p_stop"], 1.0)
        self.assertEqual(result["p_target"], 0.0)
        self.assertEqual(result["replays"], 20)

    def test_time_machine_enforces_nse_opening_range_and_last_replay_bar(self):
        plan = {
            "symbol": "RELIANCE.NS", "date": "2026-12-04", "setup": "orb",
            "entry": 2500, "stop": 2480, "target": 2540, "entry_time": "09:30",
            "opening_range": {"minutes": 15},
        }
        with self.assertRaisesRegex(tm.TMError, "9:35 AM and 3:25 PM IST"):
            tm.normalize_plan(plan)
        plan["entry_time"] = "09:35"
        self.assertEqual(tm.normalize_plan(plan)["entry_time"], "9:35 AM")
        plan["entry_time"] = "15:30"
        with self.assertRaisesRegex(tm.TMError, "3:25 PM IST"):
            tm.normalize_plan(plan)
        plan["entry_time"] = "10:00"
        plan["opening_range"] = {"minutes": 370}
        with self.assertRaisesRegex(tm.TMError, "leave a replay bar"):
            tm.normalize_plan(plan)

    def test_news_rejects_non_inr_quote(self):
        quote = {"chart": {"result": [{"meta": {
            "symbol": "RELIANCE.NS", "currency": "USD", "regularMarketPrice": 100,
            "previousClose": 99,
        }}]}}
        with self.assertRaises(news.NewsError):
            news.parse_chart(json.dumps(quote), "RELIANCE")

    def test_budget_requires_verified_fyers_symbol_master(self):
        plan = {
            "symbol": "RELIANCE.NS", "side": "buy", "date": "2026-12-04",
            "entry": 1341.6, "stop": 1320, "target": 1384.8, "setup": "orb",
        }
        config = {
            "budget": 100000, "max_loss_per_trade_inr": 5000,
            "max_order_inr": 400000, "min_order_inr": 100,
            "broker": "fyers",
        }
        result = budget.size_trade(plan, config, today="2026-12-04")
        self.assertIsNone(result["refusal"])
        self.assertIsNone(budget.bracket_order(result))
        self.assertIn("symbol master", result["refusal"])

    def test_risk_blocks_non_fyers_order_format(self):
        order = {
            "symbol": "RELIANCE", "side": "buy", "qty": "1", "type": "market",
            "time_in_force": "day", "plan": {"entry": 1341.6},
        }
        result = risk.check(
            [order], {"budget": 100000, "broker": "fyers"},
            today="2026-12-04", now=datetime.datetime(2026, 12, 4, 4, 30),
        )
        self.assertEqual(result["block"], 1)
        self.assertTrue(any("not in FYERS v3 format" in why for why in result["results"][0]["reasons"]))

    def test_budget_and_risk_reject_old_usd_config_keys(self):
        with self.assertRaises(budget.SizeError):
            budget.size_trade({}, {"max_loss_per_trade_usd": 50})
        with self.assertRaises(risk.RiskError):
            risk.check([], {"budget": 100000, "max_daily_loss_usd": 150})


if __name__ == "__main__":
    unittest.main()

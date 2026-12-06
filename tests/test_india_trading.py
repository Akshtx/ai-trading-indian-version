import unittest

from _load import load

master = load("trader_common", "fyers_symbol_master")
https = load("trader_common", "verified_https")
budget = load("trader-budget", "size")
risk = load("trader-risk", "check")
ticket = load("trader-broker", "ticket")


def master_csv(tick_size="0.1"):
    row = [
        "10100000002885", "RELIANCE INDUSTRIES LTD", "0", "1", tick_size, "INE002A01018",
        "0915-1530|1815-1915:", "2026-12-05", "", "NSE:RELIANCE-EQ", "10", "10", "2885",
        "RELIANCE", "2885", "-1.0", "XX", "10100000002885", "None", "1", "3.7",
    ]
    return (",".join(row) + "\n").encode()


class FyersTrading(unittest.TestCase):
    def setUp(self):
        self.instrument = master.parse(master_csv(), "RELIANCE")
        self.config = {
            "budget": 500000,
            "cash_buffer_pct": 10,
            "max_position_pct": 75,
            "max_order_inr": 400000,
            "min_order_inr": 100,
            "max_loss_per_trade_inr": 5000,
            "max_daily_loss_inr": 15000,
            "max_trades_per_day": 3,
            "max_orders_per_day": 10,
            "min_reward_risk": 1,
            "require_stop": True,
            "no_entries_before": "09:45",
            "no_entries_after": "15:15",
            "broker": "fyers",
            "allow_margin": False,
            "allow_short": False,
        }
        self.plan = {
            "symbol": "RELIANCE",
            "side": "buy",
            "entry": 2500,
            "stop": 2480,
            "target": 2540,
            "setup": "orb",
            "date": "2026-12-04",
            "entry_time": "10:00",
            "flat_by": "15:25",
        }

    def make_order(self):
        sizing = budget.size_trade(self.plan, self.config, cash=500000, today="2026-12-04")
        order = budget.bracket_order(sizing, self.instrument)
        self.assertIsNotNone(order, sizing["refusal"])
        return sizing, order

    def check_order(self, order, specs=None):
        return risk.check(
            [order], self.config,
            portfolio={"cash": 500000, "positions": []},
            prices={"RELIANCE": 2500},
            state={},
            today="2026-12-04",
            now=risk.parse_now("2026-12-04 10:15"),
            instrument_specs=specs if specs is not None else {"RELIANCE": self.instrument},
        )

    def test_symbol_master_uses_exact_fyers_cash_symbol_and_tick(self):
        record = self.instrument
        self.assertEqual(record["fyers_symbol"], "NSE:RELIANCE-EQ")
        self.assertEqual(str(record["tick_size"]), "0.1")
        self.assertEqual(record["lot_size"], 1)

    def test_https_never_disables_certificate_checks(self):
        context = https.ssl_context()
        self.assertEqual(context.verify_mode, 2)
        self.assertTrue(context.check_hostname)

    def test_budget_builds_preview_with_fyers_tpsl_offsets(self):
        sizing, order = self.make_order()
        self.assertEqual(order["qty"], sizing["qty"])
        self.assertEqual(order["type"], 1)
        self.assertEqual(order["side"], 1)
        self.assertEqual(order["productType"], "INTRADAY")
        self.assertEqual(order["limitPrice"], 2500)
        self.assertEqual(order["stopLoss"], 20)
        self.assertEqual(order["takeProfit"], 40)
        self.assertEqual(order["symbol"], "NSE:RELIANCE-EQ")

    def test_risk_passes_exact_valid_preview_and_ticket_never_submits(self):
        _, order = self.make_order()
        result = self.check_order(order)
        self.assertEqual(result["pass"], 1, result["results"][0]["reasons"])
        preview = ticket.ticket_json(order, 1, {
            "date": "2026-12-04", "results": result["results"],
        }, {"orders": []}, "2026-12-04")
        self.assertTrue(preview["risk_passed"])
        self.assertFalse(preview["execution_enabled"])
        self.assertNotIn("why", preview["payload"])
        self.assertNotIn("plan", preview["payload"])

    def test_risk_blocks_bad_tick_and_missing_symbol_master(self):
        _, order = self.make_order()
        order["limitPrice"] = 2500.05
        bad_tick = self.check_order(order)
        self.assertEqual(bad_tick["block"], 1)
        self.assertTrue(any("tick size" in reason for reason in bad_tick["results"][0]["reasons"]))
        no_master = self.check_order(order, specs={})
        self.assertEqual(no_master["block"], 1)
        self.assertTrue(any("symbol master" in reason for reason in no_master["results"][0]["reasons"]))

    def test_acknowledgment_requires_unconditional_single_order_yes(self):
        _, order = self.make_order()
        self.assertTrue(ticket.parse_yes("yes", order)[0])
        self.assertFalse(ticket.parse_yes("yes, place both", order)[0])
        self.assertFalse(ticket.parse_yes("yes if it stays under ₹5000", order)[0])


if __name__ == "__main__":
    unittest.main()

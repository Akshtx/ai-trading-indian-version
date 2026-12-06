import datetime
import unittest

from trader_common import india_market


class IndiaMarket(unittest.TestCase):
    def test_ist_conversion_and_naive_time_input(self):
        utc = datetime.datetime(2026, 12, 4, 3, 45)
        self.assertEqual(india_market.to_ist(utc), datetime.datetime(2026, 12, 4, 9, 15))
        self.assertEqual(india_market.parse_now("2026-12-04 09:15"), utc)
        aware = datetime.datetime(2026, 12, 4, 9, 15, tzinfo=india_market.IST)
        self.assertEqual(india_market.parse_now(aware.isoformat()), utc)

    def test_verified_nse_holiday_and_unknown_year_fail_closed(self):
        self.assertEqual(india_market.trading_day(datetime.date(2026, 1, 26)),
                         (False, "NSE holiday: Republic Day"))
        self.assertFalse(india_market.trading_day(datetime.date(2027, 1, 4))[0])
        self.assertFalse(india_market.market_status(datetime.datetime(2027, 1, 4, 4)).get("open"))

    def test_nse_regular_and_muhurat_sessions(self):
        self.assertEqual(india_market.session(datetime.date(2026, 12, 4)),
                         (datetime.time(9, 15), datetime.time(15, 30)))
        self.assertEqual(india_market.session(datetime.date(2026, 11, 8)),
                         (datetime.time(14, 20), datetime.time(15, 30)))
        self.assertTrue(india_market.market_status(datetime.datetime(2026, 11, 8, 9, 0))["open"])

    def test_nse_yahoo_and_fyers_symbol_forms(self):
        self.assertEqual(india_market.yahoo_symbol("RELIANCE"), "RELIANCE.NS")
        self.assertEqual(india_market.yahoo_symbol("NSE:RELIANCE-EQ"), "RELIANCE.NS")
        self.assertEqual(india_market.fyers_symbol("RELIANCE.NS"), "NSE:RELIANCE-EQ")
        with self.assertRaises(ValueError):
            india_market.yahoo_symbol("RELIANCE.BO")
        with self.assertRaises(ValueError):
            india_market.fyers_symbol("NFO:NIFTY")


if __name__ == "__main__":
    unittest.main()

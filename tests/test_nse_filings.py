import json
import unittest
from unittest.mock import patch

from trader_common import nse_filings


class NseFilings(unittest.TestCase):
    @patch("trader_common.nse_filings._read_url")
    def test_quarterly_results_use_nse_symbol_and_date_format(self, read_url):
        read_url.return_value = json.dumps([{"symbol": "RELIANCE"}]).encode("utf-8")
        rows = nse_filings.financial_results(
            "RELIANCE.NS", since="2026-10-01", until="2026-12-04")
        self.assertEqual(rows, [{"symbol": "RELIANCE"}])
        request_url = read_url.call_args.args[0]
        self.assertIn("index=equities", request_url)
        self.assertIn("symbol=RELIANCE", request_url)
        self.assertIn("from_date=01-10-2026", request_url)
        self.assertIn("to_date=04-12-2026", request_url)

    @patch("trader_common.nse_filings._read_url")
    def test_insider_response_must_contain_data_rows(self, read_url):
        read_url.return_value = json.dumps({"data": [{"appId": "384"}]}).encode("utf-8")
        self.assertEqual(nse_filings.insider_disclosures("RELIANCE"), [{"appId": "384"}])
        read_url.return_value = json.dumps({"data": [None]}).encode("utf-8")
        with self.assertRaises(nse_filings.NseFilingError):
            nse_filings.insider_disclosures("RELIANCE")

    def test_announcement_date_range_requires_both_bounds(self):
        with self.assertRaises(nse_filings.NseFilingError):
            nse_filings.corporate_announcements("RELIANCE", since="2026-12-01")
        with self.assertRaises(nse_filings.NseFilingError):
            nse_filings.financial_results("RELIANCE", since="December 1")

    def test_xbrl_download_rejects_non_nse_hosts(self):
        with self.assertRaises(nse_filings.NseFilingError):
            nse_filings.xbrl_bytes("https://example.com/filing.xml")
        with self.assertRaises(nse_filings.NseFilingError):
            nse_filings.xbrl_bytes("http://nsearchives.nseindia.in/filing.xml")

    def test_parse_xbrl_reports_malformed_xml(self):
        root = nse_filings.parse_xbrl(b"<xbrl><value>1</value></xbrl>")
        self.assertEqual(nse_filings.local_name(root[0].tag), "value")
        with self.assertRaises(nse_filings.NseFilingError):
            nse_filings.parse_xbrl(b"<broken>")


if __name__ == "__main__":
    unittest.main()

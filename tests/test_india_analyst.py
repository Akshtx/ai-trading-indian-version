import datetime
import unittest
from unittest.mock import patch

from _load import load

facts = load("trader-analyst", "facts")


def filing_xml(start, end, revenue, profit, eps):
    return ("""<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"
      xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:in="urn:indian-taxonomy">
      <xbrli:context id="quarter"><xbrli:entity/><xbrli:period>
      <xbrli:startDate>%s</xbrli:startDate><xbrli:endDate>%s</xbrli:endDate>
      </xbrli:period></xbrli:context>
      <xbrli:context id="segment"><xbrli:entity/><xbrli:period>
      <xbrli:startDate>%s</xbrli:startDate><xbrli:endDate>%s</xbrli:endDate>
      </xbrli:period><xbrli:scenario><xbrldi:explicitMember dimension="in:SegmentAxis">
      in:SegmentA</xbrldi:explicitMember></xbrli:scenario></xbrli:context>
      <in:RevenueFromOperations contextRef="quarter" unitRef="INR">%s</in:RevenueFromOperations>
      <in:RevenueFromOperations contextRef="segment" unitRef="INR">999999</in:RevenueFromOperations>
      <in:ProfitLossForPeriod contextRef="quarter" unitRef="INR">%s</in:ProfitLossForPeriod>
      <in:BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations
      contextRef="quarter" unitRef="INRPerShare">%s</in:BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations>
      <in:DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations
      contextRef="quarter" unitRef="INRPerShare">%s</in:DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations>
      </xbrli:xbrl>""" % (start, end, start, end, revenue, profit, eps, eps)).encode("utf-8")


class IndiaAnalyst(unittest.TestCase):
    def test_quarter_facts_exclude_segment_contexts(self):
        xml = filing_xml("2026-10-01", "2026-12-31", 100, 10, 2)
        metrics = facts._nse_quarter_metrics(xml, "31-Dec-2026")
        self.assertEqual(metrics["revenue"], 100)
        self.assertEqual(metrics["net_income"], 10)
        self.assertEqual(metrics["eps_diluted"], 2)

    @patch("trader_common.nse_filings.xbrl_bytes")
    @patch("trader_common.nse_filings.financial_results")
    def test_yoy_and_ttm_use_complete_same_basis_quarters(self, results, xbrl):
        periods = [
            ("2025-01-01", "2025-03-31", 100, 10, 1),
            ("2025-04-01", "2025-06-30", 120, 12, 1.2),
            ("2025-07-01", "2025-09-30", 130, 13, 1.3),
            ("2025-10-01", "2025-12-31", 140, 14, 1.4),
            ("2026-01-01", "2026-03-31", 150, 15, 1.5),
        ]
        rows = []
        blobs = {}
        for i, (start, end, revenue, profit, eps) in enumerate(periods):
            seq = str(i + 1)
            rows.append({
                "symbol": "RELIANCE", "companyName": "Reliance Industries Limited",
                "toDate": end, "fromDate": start, "seqNumber": seq, "xbrl": "https://nsearchives.nseindia.in/%s.xml" % seq,
                "consolidated": "Consolidated", "broadCastDate": end,
            })
            blobs[seq] = filing_xml(start, end, revenue, profit, eps)
        results.return_value = rows
        xbrl.side_effect = lambda url: blobs[url.rsplit("/", 1)[-1].split(".")[0]]

        report = facts._nse_analyse("RELIANCE", quarters=1, today=datetime.date(2026, 4, 1))
        latest = report["rows"][0]
        self.assertEqual(latest["revenue_yoy"], 50.0)
        self.assertEqual(latest["net_income_yoy"], 50.0)
        self.assertEqual(latest["eps_diluted_yoy"], 50.0)
        self.assertEqual(report["ttm"]["revenue"], 540)
        self.assertEqual(report["ttm"]["net_income"], 54)

    @patch("trader_common.nse_filings.xbrl_bytes")
    @patch("trader_common.nse_filings.financial_results")
    def test_refuses_stale_live_results_instead_of_calling_them_latest(self, results, xbrl):
        results.return_value = [{
            "symbol": "RELIANCE", "toDate": "31-Dec-2024", "consolidated": "Consolidated",
            "broadCastDate": "16-Jan-2025 20:15:20",
            "xbrl": "https://nsearchives.nseindia.in/corporate/old.xml",
        }]
        with self.assertRaisesRegex(facts.FactsError, "refusing to present it as current"):
            facts._nse_analyse("RELIANCE", quarters=1, today=datetime.date(2026, 12, 5))
        xbrl.assert_not_called()


if __name__ == "__main__":
    unittest.main()

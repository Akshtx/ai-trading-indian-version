import datetime
import unittest
from unittest.mock import patch

from _load import load

insider = load("trader-insider", "insider")


XML = b"""<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"
  xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:in="urn:indian-taxonomy">
  <xbrli:context id="MainI"><xbrli:entity/><xbrli:period><xbrli:instant>2026-12-03</xbrli:instant>
  </xbrli:period></xbrli:context>
  <xbrli:context id="Disclosure1"><xbrli:entity/><xbrli:period><xbrli:instant>2026-12-03</xbrli:instant>
  </xbrli:period><xbrli:scenario><xbrldi:typedMember dimension="in:DisclosureAxis">
  Disclosure1</xbrldi:typedMember></xbrli:scenario></xbrli:context>
  <in:Symbol contextRef="MainI">RELIANCE</in:Symbol>
  <in:NameOfTheCompany contextRef="MainI">Reliance Industries Limited</in:NameOfTheCompany>
  <in:DateOfFiling contextRef="MainI">2026-12-03</in:DateOfFiling>
  <in:DisclosureUnderRegulation contextRef="MainI">Regulation 7 (2)</in:DisclosureUnderRegulation>
  <in:NameOfThePerson contextRef="Disclosure1">Example Person</in:NameOfThePerson>
  <in:CategoryOfPerson contextRef="Disclosure1">Designated Person</in:CategoryOfPerson>
  <in:TypeOfInstrument contextRef="Disclosure1">Equity</in:TypeOfInstrument>
  <in:SecuritiesAcquiredOrDisposedTransactionType contextRef="Disclosure1">Buy</in:SecuritiesAcquiredOrDisposedTransactionType>
  <in:SecuritiesAcquiredOrDisposedNumberOfSecurity contextRef="Disclosure1">100</in:SecuritiesAcquiredOrDisposedNumberOfSecurity>
  <in:SecuritiesAcquiredOrDisposedValueOfSecurity contextRef="Disclosure1">12500</in:SecuritiesAcquiredOrDisposedValueOfSecurity>
  <in:DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate contextRef="Disclosure1">2026-12-01</in:DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate>
  <in:DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyToDate contextRef="Disclosure1">2026-12-01</in:DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyToDate>
  <in:ModeOfAcquisitionOrDisposal contextRef="Disclosure1">Market Purchase</in:ModeOfAcquisitionOrDisposal>
</xbrli:xbrl>"""


class IndiaInsider(unittest.TestCase):
    def setUp(self):
        self.filing = {
            "appId": "123", "symbol": "RELIANCE", "companyName": "Reliance Industries Limited",
            "regulation": "Regulation 7 (2)", "broadcastDateTime": "03-Dec-2026 16:00:00",
            "xmlFileName": "https://nsearchives.nseindia.in/filing.xml",
        }

    def test_parse_person_level_filing_and_disclosure_delay(self):
        rows = insider.parse_disclosure(XML, self.filing)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["person"], "Example Person")
        self.assertEqual(rows[0]["transaction"], "Buy")
        self.assertEqual(rows[0]["securities"], 100)
        self.assertEqual(rows[0]["value_inr"], 12500)
        self.assertEqual(rows[0]["delay_days"], 2)

    @patch.object(insider, "_xbrl", return_value=XML)
    @patch.object(insider, "_filings")
    def test_check_emits_new_filing_once_and_marks_holding(self, filings, xbrl):
        filings.return_value = [self.filing]
        state = {}
        now = datetime.datetime(2026, 12, 4, 10, 0)
        rows, errors = insider.check(["RELIANCE"], state, now, portfolio=None)
        self.assertEqual(errors, [])
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["held"])
        self.assertIn("123", state["seen"])

        rows, errors = insider.check(["RELIANCE"], state, now, portfolio=None)
        self.assertEqual(rows, [])
        self.assertEqual(errors, [])
        xbrl.assert_called_once()

    def test_nse_symbols_only(self):
        self.assertEqual(insider.watch_symbols(["RELIANCE.NS"]), ["RELIANCE"])
        with self.assertRaises(insider.InsiderError):
            insider.watch_symbols(["RELIANCE.BO"])


if __name__ == "__main__":
    unittest.main()

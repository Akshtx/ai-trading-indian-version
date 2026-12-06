#!/usr/bin/env python3
"""Analyze NSE quarterly financial results reported in XBRL."""

import argparse
import datetime as _dt
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from trader_common import india_market, nse_filings


class FactsError(Exception):
    """A filing could not be read or analyzed safely."""


MAX_RESULT_AGE_DAYS = 200


def _nse_date(value):
    if not value:
        return None
    for fmt in ("%d-%b-%Y", "%d-%B-%Y"):
        try:
            return _dt.datetime.strptime(str(value), fmt).date()
        except ValueError:
            pass
    try:
        return _dt.date.fromisoformat(str(value))
    except ValueError:
        return None


def _nse_contexts(root):
    contexts = {}
    for element in root.iter():
        if nse_filings.local_name(element.tag) != "context":
            continue
        period = next((child for child in element if nse_filings.local_name(child.tag) == "period"), None)
        if period is None:
            continue
        values = {nse_filings.local_name(child.tag): (child.text or "").strip() for child in period}
        start, end = _nse_date(values.get("startDate")), _nse_date(values.get("endDate"))
        if not start or not end:
            continue
        dimensional = any(nse_filings.local_name(node.tag) in ("explicitMember", "typedMember")
                          for node in element.iter())
        contexts[element.get("id")] = {
            "start": start, "end": end, "days": (end - start).days, "dimensional": dimensional,
        }
    return contexts


def _nse_quarter_metrics(xml_bytes, expected_end):
    root = nse_filings.parse_xbrl(xml_bytes)
    contexts = _nse_contexts(root)
    target_end = _nse_date(expected_end)
    if not target_end:
        raise FactsError("NSE result has an invalid quarter-end date: %r" % expected_end)
    metric_names = {
        "revenue": ("RevenueFromOperations", "Revenue", "Income"),
        "gross_profit": ("GrossProfit",),
        "operating_income": ("OperatingProfit", "OperatingProfitLoss"),
        "profit_before_tax": ("ProfitBeforeTax",),
        "net_income": ("ProfitLossForPeriod", "ProfitLossForPeriodFromContinuingOperations", "ProfitLoss"),
        "eps_basic": (
            "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
            "BasicEarningsLossPerShareFromContinuingOperations",
        ),
        "eps_diluted": (
            "DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
            "DilutedEarningsLossPerShareFromContinuingOperations",
        ),
    }
    values = {}
    starts = set()
    for element in root:
        context = contexts.get(element.get("contextRef"))
        if not context or context["dimensional"] or context["end"] != target_end:
            continue
        if not 80 <= context["days"] <= 110:
            continue
        starts.add(context["start"])
        name = nse_filings.local_name(element.tag)
        try:
            number = float((element.text or "").strip())
        except ValueError:
            continue
        if math.isfinite(number):
            values.setdefault(name, number)
    if not starts:
        raise FactsError("NSE XBRL has no non-dimensional quarterly context ending %s" % target_end)
    metrics = {}
    for metric, choices in metric_names.items():
        metrics[metric] = next((values[name] for name in choices if name in values), None)
    return {"start": min(starts).isoformat(), "end": target_end.isoformat(), **metrics}


def _nse_result_rows(symbol, offline=None):
    if offline:
        path = os.path.join(offline, "financial-results-%s.json" % symbol)
        if not os.path.isfile(path):
            raise FactsError("offline: no financial-results file at %s" % path)
        try:
            with open(path, encoding="utf-8") as fh:
                rows = json.load(fh)
        except (OSError, ValueError) as exc:
            raise FactsError("could not read %s: %s" % (path, exc))
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise FactsError("%s must contain a list of NSE financial-result records" % path)
        return rows
    try:
        return nse_filings.financial_results(symbol)
    except (nse_filings.NseFilingError, ValueError) as exc:
        raise FactsError(str(exc))


def _nse_read_xbrl(row, symbol, offline=None):
    seq = str(row.get("seqNumber") or row.get("seq_id") or "")
    if offline:
        path = os.path.join(offline, "xbrl-%s.xml" % seq)
        if not seq or not os.path.isfile(path):
            raise FactsError("offline: no XBRL attachment for %s at %s" % (symbol, path))
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError as exc:
            raise FactsError("could not read %s: %s" % (path, exc))
    try:
        return nse_filings.xbrl_bytes(row.get("xbrl"))
    except nse_filings.NseFilingError as exc:
        raise FactsError("%s: %s" % (symbol, exc))


def _nse_basis(rows):
    consolidated = [row for row in rows if str(row.get("consolidated", "")).lower() == "consolidated"]
    if consolidated:
        return consolidated, "Consolidated"
    standalone = [row for row in rows if "non-consolidated" in str(row.get("consolidated", "")).lower()]
    if standalone:
        return standalone, "Standalone (NSE labels: Non-Consolidated)"
    return rows, "basis not identified by NSE response"


def pct(current, prior):
    if current is None or prior in (None, 0):
        return None
    return round(100.0 * (current - prior) / abs(prior), 1)


def margin(part, whole):
    if part is None or not whole:
        return None
    return round(100.0 * part / whole, 1)


def _nse_analyse(symbol, quarters=6, offline=None, today=None):
    if not 1 <= quarters <= 20:
        raise FactsError("quarters must be between 1 and 20")
    rows = _nse_result_rows(symbol, offline)
    rows = [row for row in rows if str(row.get("symbol", "")).upper() == symbol]
    rows, basis = _nse_basis(rows)
    latest = {}
    for row in rows:
        end = _nse_date(row.get("toDate"))
        if not end:
            continue
        stamp = str(row.get("broadCastDate") or row.get("broadcastDateTime") or "")
        old = latest.get(end)
        if old is None or stamp > old[0]:
            latest[end] = (stamp, row)
    if not offline and latest:
        today = today or india_market.to_ist(_dt.datetime.now(_dt.timezone.utc)).date()
        newest = max(latest)
        age = (today - newest).days
        if age > MAX_RESULT_AGE_DAYS:
            raise FactsError("NSE financial-results data for %s stops at %s (%d days old); "
                             "refusing to present it as current" % (symbol, newest, age))
    candidates = [latest[end][1] for end in sorted(latest, reverse=True)[:quarters + 4]]
    parsed = []
    for index, row in enumerate(candidates):
        if not row.get("xbrl"):
            continue
        if index and not offline:
            time.sleep(0.2)
        try:
            values = _nse_quarter_metrics(_nse_read_xbrl(row, symbol, offline), row.get("toDate"))
        except (FactsError, nse_filings.NseFilingError) as exc:
            raise FactsError("NSE filing %s for %s could not be analysed: %s"
                             % (row.get("seqNumber", "?"), symbol, exc))
        parsed.append({
            **values,
            "fiscal_year": row.get("financialYear"),
            "period": row.get("relatingTo"),
            "basis": row.get("consolidated"),
            "filed": row.get("broadCastDate") or row.get("broadcastDateTime"),
            "filing_url": row.get("xbrl"),
            "seq_number": row.get("seqNumber"),
        })
    parsed.sort(key=lambda row: row["end"], reverse=True)
    if not parsed:
        raise FactsError("NSE returned no parseable quarterly XBRL results for %s" % symbol)
    rows_out = parsed[:quarters]
    for current in rows_out:
        end = _dt.date.fromisoformat(current["end"])
        prior_end = end.replace(year=end.year - 1)
        prior = min(parsed, key=lambda row: abs((_dt.date.fromisoformat(row["end"]) - prior_end).days))
        if abs((_dt.date.fromisoformat(prior["end"]) - prior_end).days) > 10:
            prior = {}
        for key in ("revenue", "net_income", "eps_diluted"):
            current[key + "_yoy"] = pct(current.get(key), prior.get(key)) if prior else None
        current["gross_margin"] = margin(current.get("gross_profit"), current.get("revenue"))
        current["operating_margin"] = margin(current.get("operating_income"), current.get("revenue"))
        current["net_margin"] = margin(current.get("net_income"), current.get("revenue"))
    ttm = {}
    last4 = sorted(parsed, key=lambda row: row["end"], reverse=True)[:4]
    if len(last4) == 4:
        chronological = sorted(last4, key=lambda row: row["end"])
        dates = [_dt.date.fromisoformat(row["end"]) for row in chronological]
        starts = [_dt.date.fromisoformat(row["start"]) for row in chronological]
        gaps = [(right - left).days for left, right in zip(dates, dates[1:])]
        coverage = (dates[-1] - starts[0]).days
        if 350 <= coverage <= 380 and all(70 <= gap <= 110 for gap in gaps):
            for key in ("revenue", "gross_profit", "operating_income", "profit_before_tax", "net_income",
                        "eps_basic", "eps_diluted"):
                values = [row.get(key) for row in chronological]
                if all(value is not None for value in values):
                    ttm[key] = sum(values)
    return {"entity": candidates[0].get("companyName") or symbol, "symbol": symbol, "currency": "INR",
            "basis": basis, "rows": rows_out, "ttm": ttm, "source": "NSE financial results XBRL"}


def _nse_money(value):
    return "-" if value is None else "₹{:,.2f} Cr".format(value / 10000000)


def _nse_percent(value):
    return "-" if value is None else "%+.1f%%" % value


def _nse_render(result):
    lines = ["%s (%s), %s; values in ₹ crore except EPS. Source: NSE financial-results XBRL."
             % (result["entity"], result["symbol"] + ".NS", result["basis"]), ""]
    lines.append("%-11s %-18s %12s %8s %12s %8s %8s" %
                 ("quarter end", "reported period", "revenue", "rev YoY", "net profit", "profit YoY", "EPS"))
    for row in result["rows"]:
        eps = "-" if row.get("eps_diluted") is None else "₹%.2f" % row["eps_diluted"]
        lines.append("%-11s %-18s %12s %8s %12s %8s %8s" %
                     (row["end"], str(row.get("period") or "")[:18], _nse_money(row.get("revenue")),
                      _nse_percent(row.get("revenue_yoy")), _nse_money(row.get("net_income")),
                      _nse_percent(row.get("net_income_yoy")), eps))
    latest = result["rows"][0]
    lines.append("")
    lines.append("Margins on latest reported quarter: gross %s, operating %s, net %s." %
                 tuple("-" if latest.get(key) is None else "%.1f%%" % latest[key]
                       for key in ("gross_margin", "operating_margin", "net_margin")))
    if result["ttm"]:
        lines.append("Trailing four reported quarters: revenue %s; net profit %s; diluted EPS %s." %
                     (_nse_money(result["ttm"].get("revenue")),
                      _nse_money(result["ttm"].get("net_income")),
                      "-" if result["ttm"].get("eps_diluted") is None
                      else "₹%.2f" % result["ttm"]["eps_diluted"]))
    lines.append("Latest filing: %s" % latest.get("filing_url"))
    lines.append("NSE public endpoints are undocumented and may change; verify the filing before acting.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="NSE quarterly results analyst (XBRL).")
    ap.add_argument("tickers", nargs="*", help="NSE symbols, e.g. RELIANCE SBIN")
    ap.add_argument("--quarters", type=int, default=6)
    ap.add_argument("--metrics", metavar="FILE", help="merge latest metrics by NSE symbol into JSON")
    ap.add_argument("--offline", metavar="DIR", help="financial-results-SYMBOL.json and xbrl-SEQ.xml fixtures")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.tickers:
        ap.print_help()
        return 2
    try:
        tickers = [india_market.nse_symbol(ticker) for ticker in args.tickers]
    except ValueError as exc:
        print("facts: %s" % exc, file=sys.stderr)
        return 2
    results, metric_rows, failed = [], [], 0
    for ticker in tickers:
        try:
            result = _nse_analyse(ticker, args.quarters, args.offline)
        except (FactsError, ValueError) as exc:
            print("facts: %s: %s" % (ticker, exc), file=sys.stderr)
            failed += 1
            continue
        results.append(result)
        latest, ttm = result["rows"][0], result["ttm"]
        metric_rows.append({
            "ticker": ticker, "name": result["entity"], "source": result["source"],
            "basis": result["basis"], "period_end": latest["end"],
            "revenue_ttm_inr": ttm.get("revenue"), "net_income_ttm_inr": ttm.get("net_income"),
            "diluted_eps_ttm_inr": ttm.get("eps_diluted"),
            "revenue_growth_yoy_pct": latest.get("revenue_yoy"),
            "net_income_growth_yoy_pct": latest.get("net_income_yoy"),
            "diluted_eps_growth_yoy_pct": latest.get("eps_diluted_yoy"),
            "gross_margin_pct": latest.get("gross_margin"),
            "operating_margin_pct": latest.get("operating_margin"),
            "net_margin_pct": latest.get("net_margin"),
        })
        if not args.json:
            print(_nse_render(result))
    if args.json:
        print(json.dumps(results, indent=2))
    if args.metrics and metric_rows:
        existing = {}
        if os.path.isfile(args.metrics):
            with open(args.metrics, encoding="utf-8") as fh:
                doc = json.load(fh)
            existing = {row["ticker"]: row for row in doc.get("companies", [])}
        for row in metric_rows:
            existing[row["ticker"]] = row
        folder = os.path.dirname(args.metrics)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.metrics, "w", encoding="utf-8") as fh:
            json.dump({"as_of": india_market.to_ist(_dt.datetime.now(_dt.timezone.utc)).date().isoformat(),
                       "companies": sorted(existing.values(), key=lambda row: row["ticker"])},
                      fh, indent=2)
            fh.write("\n")
    return 0 if results and not failed else (1 if results else 2)


if __name__ == "__main__":
    sys.exit(main())

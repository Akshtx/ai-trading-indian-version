#!/usr/bin/env python3
"""Monitor NSE insider-trading disclosures for listed equity symbols."""

import argparse
import datetime
import json
import os
import sys
import time

_SKILLS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SKILLS_ROOT not in sys.path:
    sys.path.insert(0, _SKILLS_ROOT)
from trader_common import india_market, nse_filings

DEFAULT_DAYS = 30


class InsiderError(Exception):
    pass


def _date(value):
    if not value:
        return None
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def _datetime(value):
    if not value:
        return None
    value = str(value).strip()
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y"):
        try:
            return datetime.datetime.strptime(value, fmt)
        except ValueError:
            pass
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo:
        parsed = parsed.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return parsed


def _facts(root):
    by_context = {}
    for element in root:
        context = element.get("contextRef")
        if not context:
            continue
        by_context.setdefault(context, {})[nse_filings.local_name(element.tag)] = (element.text or "").strip()
    return by_context


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_disclosure(data, filing):
    """Parse NSE PIT XBRL facts into one row per disclosure context."""
    root = nse_filings.parse_xbrl(data)
    contexts = _facts(root)
    main = contexts.get("MainI", {})
    disclosures = []
    for context_id, values in contexts.items():
        if context_id == "MainI" or not values.get("NameOfThePerson"):
            continue
        trade_from = values.get("DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate")
        trade_to = values.get("DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyToDate")
        filing_date = main.get("DateOfFiling")
        trade_day, filed_day = _date(trade_to or trade_from), _date(filing_date)
        disclosures.append({
            "app_id": str(filing.get("appId") or ""),
            "symbol": str(main.get("Symbol") or filing.get("symbol") or "").upper(),
            "company": main.get("NameOfTheCompany") or filing.get("companyName") or "",
            "isin": main.get("ISINCode"),
            "person": values.get("NameOfThePerson"),
            "category": values.get("CategoryOfPerson"),
            "instrument": values.get("TypeOfInstrument"),
            "transaction": values.get("SecuritiesAcquiredOrDisposedTransactionType"),
            "securities": _number(values.get("SecuritiesAcquiredOrDisposedNumberOfSecurity")),
            "value_inr": _number(values.get("SecuritiesAcquiredOrDisposedValueOfSecurity")),
            "held_before": _number(values.get("SecuritiesHeldPriorToAcquisitionOrDisposalNumberOfSecurity")),
            "held_after": _number(values.get("SecuritiesHeldPostAcquistionOrDisposalNumberOfSecurity")),
            "trade_from": trade_from,
            "trade_to": trade_to,
            "mode": values.get("ModeOfAcquisitionOrDisposal"),
            "regulation": main.get("DisclosureUnderRegulation") or filing.get("regulation"),
            "filed": filing_date,
            "broadcast_at": filing.get("broadcastDateTime") or filing.get("exchdisstime"),
            "delay_days": (filed_day - trade_day).days if filed_day and trade_day else None,
            "revision_of": filing.get("prevAppId"),
            "source": filing.get("xmlFileName") or filing.get("ixbrl"),
        })
    if not disclosures:
        raise InsiderError("NSE XBRL contains no person-level disclosure contexts")
    return disclosures


def _read_json(path, default=None):
    if not os.path.isfile(path):
        return default
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        raise InsiderError("could not read %s: %s" % (path, exc))


def watch_symbols(tickers=None, portfolio="trader/portfolio.json",
                  watchlist="trader/watchlist.json", plan="trader/plan.json"):
    if tickers:
        source = tickers
    else:
        source = []
        for path, key in ((watchlist, "hits"), (portfolio, "positions")):
            doc = _read_json(path, {}) or {}
            for row in doc.get(key, []):
                symbol = row.get("symbol") or row.get("ticker")
                if symbol:
                    source.append(symbol)
        plan_doc = _read_json(plan, {}) or {}
        if plan_doc.get("symbol"):
            source.append(plan_doc["symbol"])
    try:
        return sorted({india_market.nse_symbol(symbol) for symbol in source})
    except ValueError as exc:
        raise InsiderError(str(exc))


def _filings(symbol, offline=None):
    if offline:
        path = os.path.join(offline, "insider-filings-%s.json" % symbol)
        doc = _read_json(path)
        if not isinstance(doc, list) or any(not isinstance(row, dict) for row in doc):
            raise InsiderError("offline file must be a list of NSE insider filings: %s" % path)
        return doc
    try:
        return nse_filings.insider_disclosures(symbol)
    except nse_filings.NseFilingError as exc:
        raise InsiderError(str(exc))


def _xbrl(filing, symbol, offline=None):
    if offline:
        app_id = str(filing.get("appId") or "")
        path = os.path.join(offline, "insider-xbrl-%s.xml" % app_id)
        if not app_id or not os.path.isfile(path):
            raise InsiderError("offline: no XBRL attachment for filing %s at %s" % (app_id, path))
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError as exc:
            raise InsiderError("could not read %s: %s" % (path, exc))
    try:
        return nse_filings.xbrl_bytes(filing.get("xmlFileName") or filing.get("ixbrl"))
    except nse_filings.NseFilingError as exc:
        raise InsiderError("%s filing %s: %s" % (symbol, filing.get("appId"), exc))


def _holding_symbols(portfolio):
    symbols = set()
    doc = _read_json(portfolio, {}) or {}
    for row in doc.get("positions", []):
        value = row.get("symbol") or row.get("ticker")
        if value:
            try:
                symbols.add(india_market.nse_symbol(value))
            except ValueError:
                continue
    return symbols


def check(symbols, state, now_utc, since_days=DEFAULT_DAYS, offline=None, portfolio=None):
    """Fetch unseen recent filings; return parsed disclosures and request errors."""
    now_ist = india_market.to_ist(now_utc)
    cutoff = now_ist.date() - datetime.timedelta(days=since_days)
    seen = state.setdefault("seen", {})
    held = _holding_symbols(portfolio) if portfolio else set()
    disclosures, errors = [], []
    for symbol in symbols:
        try:
            filings = _filings(symbol, offline)
        except InsiderError as exc:
            errors.append("%s: %s" % (symbol, exc))
            continue
        for filing in filings:
            app_id = str(filing.get("appId") or "")
            if not app_id or app_id in seen:
                continue
            stamp = _datetime(filing.get("broadcastDateTime") or filing.get("exchdisstime"))
            if stamp and stamp.date() < cutoff:
                continue
            if disclosures and not offline:
                time.sleep(0.2)
            try:
                rows = parse_disclosure(_xbrl(filing, symbol, offline), filing)
            except (InsiderError, nse_filings.NseFilingError) as exc:
                errors.append("%s filing %s: %s" % (symbol, app_id, exc))
                continue
            for row in rows:
                row["held"] = row["symbol"] in held
            disclosures.extend(rows)
            seen[app_id] = now_utc.isoformat()
    disclosures.sort(key=lambda row: row.get("broadcast_at") or "", reverse=True)
    state["last_check"] = now_utc.isoformat()
    return disclosures, errors


def _money(value):
    return "-" if value is None else "₹{:,.2f}".format(value)


def render(rows, errors, checked_at):
    lines = []
    if rows:
        for row in rows:
            action = row.get("transaction") or "transaction type not reported"
            period = row.get("trade_from") or "trade date not reported"
            if row.get("trade_to") and row["trade_to"] != period:
                period += " to " + row["trade_to"]
            lag = "disclosure lag %d days" % row["delay_days"] if row.get("delay_days") is not None else \
                "disclosure lag not available"
            held = "  [matches your holdings]" if row.get("held") else ""
            lines.append("NSE disclosure %s: %s (%s.NS), %s, %s %s %s securities, "
                         "%s, %s.%s" % (
                             row["app_id"], row["company"], row["symbol"], row["person"],
                             row.get("category") or "category unavailable", action,
                             row.get("securities") if row.get("securities") is not None else "unknown number",
                             _money(row.get("value_inr")), lag, held))
            lines.append("  Instrument: %s; regulation: %s; filed %s; source: %s" % (
                row.get("instrument") or "not stated", row.get("regulation") or "not stated",
                row.get("filed") or row.get("broadcast_at") or "date not stated", row.get("source") or "NSE"))
            lines.append("  Trade date(s): %s. Public disclosure, not a real-time trade signal." % period)
            if row.get("revision_of"):
                lines.append("  This filing identifies itself as a revision of filing %s." % row["revision_of"])
    else:
        lines.append("No new NSE insider disclosures in the selected window.")
    lines.extend("note: " + error for error in errors)
    lines.append("Checked %s IST. Public filings can arrive after the transaction; verify the source filing." %
                 india_market.to_ist(checked_at).strftime("%Y-%m-%d %H:%M"))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", nargs="*", help="NSE symbols; default: watchlist, plan, and portfolio")
    parser.add_argument("--watchlist", default="trader/watchlist.json")
    parser.add_argument("--plan", default="trader/plan.json")
    parser.add_argument("--portfolio", default="trader/portfolio.json")
    parser.add_argument("--state", default="trader/state/insider.json")
    parser.add_argument("--since-days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--offline", metavar="DIR", help="offline NSE JSON/XML fixtures")
    parser.add_argument("--now", help="ISO timestamp; naive timestamps are interpreted as IST")
    parser.add_argument("--dry-run", action="store_true", help="do not write deduplication state")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.since_days < 0:
        parser.error("--since-days must be non-negative")
    try:
        symbols = watch_symbols(args.tickers, args.portfolio, args.watchlist, args.plan)
        if not symbols:
            raise InsiderError("no symbols; pass --tickers or populate watchlist, plan, or portfolio")
        now = india_market.parse_now(args.now, InsiderError)
        state = _read_json(args.state, {}) or {}
        rows, errors = check(symbols, state, now, args.since_days, args.offline, args.portfolio)
    except (InsiderError, ValueError) as exc:
        print("insider: %s" % exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"checked": now.isoformat(), "disclosures": rows, "notes": errors}, indent=2))
    else:
        sys.stdout.write(render(rows, errors, now))
    if not args.dry_run:
        folder = os.path.dirname(args.state)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.state, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
            fh.write("\n")
    return 0 if rows else (2 if errors else 1)


if __name__ == "__main__":
    sys.exit(main())

---
name: trader-scanner
description: >-
  Scans NSE cash-equity symbols for daily-close setups and intraday opening-range
  breakouts. Builds the EQ-series universe from NSE's public security list,
  requests Yahoo Finance charts with .NS symbols, applies India Standard Time
  and the verified NSE calendar, and writes trader/watchlist.json. A match is
  a chart condition, not a buy recommendation. Use for NSE scans and watchlists.
argument-hint: "[universe | daily | orb] [--at HH:MM IST]"
---

# trader-scanner

The scanner finds NSE EQ-series symbols whose charts match selected rules.
It does not pick trades or claim that a setup will work.

```bash
python3 "${CLAUDE_SKILL_DIR}/scan.py" universe
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily --symbols RELIANCE,TCS
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --at 10:15
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --watchlist trader/watchlist.json --json
```

`universe` reads the public NSE security list and keeps supported equity
series; daily and intraday prices come from Yahoo's unofficial chart
endpoints, using `SYMBOL.NS`. Internal symbols are bare NSE symbols.

## Sessions and rules

- NSE cash hours are 09:15-15:30 IST. The opening range defaults to the first
  15 minutes (09:15, 09:20, and 09:25 five-minute bars).
- `daily` checks the recent daily closes for 20-day breakouts, flags,
  reclaimed averages, and oversold conditions.
- `orb` requires a completed bar to close above the opening-range high. A
  wick or in-progress bar is not a trigger.
- The verified holiday calendar currently covers 2026 only. Unknown years
  fail closed; verify later-year sessions against NSE notices.
- Yahoo data can lag, be incomplete, or be rate limited. The report must say
  how many symbols were fetched, usable, skipped, and matched.

## Files and handoff

- `trader/universe.txt`: generated symbol/name list.
- `trader/watchlist.json`: hits and scan metadata, consumed by news and entry.
- `trader/config.json`: optional entry cutoff in IST.

Run news before entry. Tell the user that results matched chart rules, not
that a stock is a buy. Education and tooling, not financial advice.

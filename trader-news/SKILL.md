---
name: trader-news
description: >-
  Checks Yahoo Finance headlines and official NSE corporate-announcement
  metadata for Indian NSE symbols, shows delayed Yahoo price moves in IST, and
  reports only unseen items. NSE website endpoints are undocumented and can
  change; every filing link must be verified at source. Use for NSE company
  news, filing checks, and watchlist briefings.
argument-hint: "[NSE symbols]"
---

# trader-news

Reads Yahoo Finance RSS and NSE's public corporate-announcements endpoint
for symbols in the watchlist, plan, portfolio, or `--tickers`. It also
compares a delayed Yahoo quote with the previous close. Headlines are leads,
not facts; do not make a trading recommendation from them.

```bash
python3 "${CLAUDE_SKILL_DIR}/news.py"
python3 "${CLAUDE_SKILL_DIR}/news.py" --tickers RELIANCE SBIN --hours 24
python3 "${CLAUDE_SKILL_DIR}/news.py" --json --dry-run
```

The NSE endpoint is used by NSE's website but is undocumented. It may change,
be rate-limited, or fail. The installed NSE MCP does not provide corporate
announcement records, so this skill uses NSE's public website endpoint and
labels that limitation. Never bypass TLS verification or substitute stale
data without saying so.

## Files and output

- Reads `trader/watchlist.json`, `trader/plan.json`, and
  `trader/portfolio.json` unless symbols are passed.
- Stores seen item IDs in `trader/state/news.json`; `--dry-run` leaves state
  unchanged and `--all` includes previously seen items.
- Yahoo quotes must be INR and match the requested `.NS` symbol.
- Announcement timestamps are interpreted in IST; published links are kept
  only for NSE's official website/archive hosts.
- The first NSE check uses a bounded recent date window. `--offline DIR`
  accepts `yahoo-SYMBOL.xml`, `chart-SYMBOL.json`, and
  `nse-announcements-SYMBOL.json` fixtures.

Report the source and link, time in IST, affected ticker, and relevant tags.
Say when an item could not be fetched or a price is delayed. Do not infer the
meaning of an unread filing. Not financial advice; nothing here places orders.

---
name: trader-entry
description: >-
  Watches an NSE cash-equity setup bar by bar and reports a trigger only after
  a complete Yahoo 1-minute or 5-minute bar closes above the opening-range
  high or a user-specified level. Uses .NS symbols and IST, writes
  trader/entry.json for the exit planner, and never places an order. Use to
  monitor an NSE breakout or time an entry.
argument-hint: "[NSE symbol] [--setup orb|level]"
---

# trader-entry

Confirms whether a completed candle closes above the setup level. A wick,
live tick, or in-progress candle never counts. Long-side setups only.

```bash
python3 "${CLAUDE_SKILL_DIR}/entry.py" check RELIANCE --write
python3 "${CLAUDE_SKILL_DIR}/entry.py" check RELIANCE --setup level --level 2500
python3 "${CLAUDE_SKILL_DIR}/entry.py" watch RELIANCE --until 15:00
python3 "${CLAUDE_SKILL_DIR}/entry.py" watchlist
```

The opening range defaults to 15 minutes from 09:15 IST: the 09:15, 09:20,
and 09:25 five-minute bars. It triggers on the first completed bar afterward
that closes above the high. The status is waiting, triggered, expired, or no
data. `--now` interprets a naive timestamp as IST; `--offline` reads saved
Yahoo chart JSON or gzip files.

Yahoo's chart endpoint is unofficial and delayed. State the source and time,
and say when a trigger is stale. The verified NSE calendar currently covers
2026 only; unknown years fail closed. A trigger is information, not an order
or a recommendation. Hand a confirmed entry to `trader-exit`.
Education and tooling, not financial advice.

---
name: trader-alerts
description: >-
  Sets and checks NSE cash-equity price, stop, target, percent-move, time, and
  opening-bell alerts using Yahoo delayed quotes. Converts all times to IST,
  uses the verified NSE calendar, and can write trader/prices.json for sizing
  and risk checks. Alerts do not place, cancel, or modify orders. Use for NSE
  price watches, reminders, or market-hours questions.
argument-hint: "[NSE symbol] [price]"
---

# trader-alerts

Alerts report that a price or time condition was met. Quotes are unofficial
and delayed; a level can be crossed between checks. An alert is not a fill
and does not close a position.

```bash
python3 "${CLAUDE_SKILL_DIR}/alerts.py" clock
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --from-plan
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol RELIANCE --stop 2480
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --at 15:25 --label "flat by close"
python3 "${CLAUDE_SKILL_DIR}/alerts.py" check
python3 "${CLAUDE_SKILL_DIR}/alerts.py" quote RELIANCE --write
```

NSE cash hours are 09:15-15:30 IST. The verified holiday calendar currently
covers 2026 only; later years fail closed. Quotes use Yahoo Finance's `.NS`
chart endpoint and must be INR. The optional Stooq source is not relied on
for official prices.

Reads `trader/plan.json`, `trader/portfolio.json`, and
`trader/alerts.json`; writes alert rules, one-time ring state, and optionally
`trader/prices.json`. Price timestamps are retained so trader-risk can reject
stale quotes. `--offline` uses saved fixtures; `--now` naive timestamps mean
IST. Never describe delayed data as live or present an alert as an instruction
to trade. Education and tooling, not financial advice.

---
name: trader-risk
description: >-
  Checks FYERS v3 preview payloads for NSE cash equities against INR loss,
  reward:risk, cash, position, order, daily trade, IST window, NSE calendar,
  FYERS tick/lot, duplicates, and blocked-symbol limits. Records a fingerprint
  of each exact payload. A PASS is a local check only; no order is submitted.
  Use before reviewing any proposed order.
argument-hint: "[orders.json]"
---

# trader-risk

Runs local pre-trade checks on the exact FYERS payload created by
trader-budget or trader-broker flatten. A PASS is not broker approval or a
guarantee of execution. This project has no order connection.

```bash
python3 "${CLAUDE_SKILL_DIR}/check.py"
python3 "${CLAUDE_SKILL_DIR}/check.py" --json --no-write
python3 "${CLAUDE_SKILL_DIR}/check.py" --now "2026-12-04 10:15"
```

Reads `trader/orders.json`, INR config, optional portfolio/prices, broker
history, and a fresh FYERS symbol master. If the symbol master cannot be
loaded, the instrument is absent, the payload is not FYERS v3
`INTRADAY`/`DAY`, or a price/quantity violates tick/lot size, the order is
blocked. The symbol master cache is `trader/state/fyers_nse_cm.csv`.

Entry checks include whole-share size, blocked ticker, cash buffer, position
and order caps, required bracket stop/target offsets, maximum loss per trade
and day, minimum reward:risk, duplicate/order/trade limits, and the IST entry
window. Selling more shares than held is blocked unless shorting is enabled.
An exit that only reduces a held position is not blocked by entry-window or
daily-loss rules.

NSE market hours are 09:15-15:30 IST. The verified holiday calendar covers
2026 only; unknown years fail closed. The check records results and exact
payload fingerprints in `trader/state/risk.json`. If an order changes, run
the check again.

Report PASS/BLOCK and every reason. Never alter limits or order fields to
force a pass. No submission follows a PASS. Education, not financial advice.

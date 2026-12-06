---
name: trader-budget
description: >-
  Sizes an NSE cash-equity long in whole shares against INR max loss, cash
  buffer, position cap, and order cap. Reads trader/plan.json, checks a fresh
  FYERS NSE cash symbol-master row, and writes a documented FYERS v3 limit
  bracket preview only when prices align to the instrument tick size. It
  never submits orders. Use for share sizing and INR risk limits.
argument-hint: "[budget in INR]"
---

# trader-budget

Sizes one planned trade from `trader/plan.json`. It refuses zero shares,
invalid reward:risk, stale/missing FYERS symbol data, and prices that do not
align with the official tick size.

```bash
python3 "${CLAUDE_SKILL_DIR}/size.py" --write
python3 "${CLAUDE_SKILL_DIR}/size.py" --limit 2500 --json
python3 "${CLAUDE_SKILL_DIR}/size.py" --now "2026-12-04 10:15"
```

Copy `config.example.json` to `trader/config.json` and set the budget in INR,
cash buffer, max position/order, max loss per trade/day, trade limits, IST
entry window, and blocked symbols. Defaults disable execution, options, and
margin; shorts are disallowed unless deliberately configured.

The size is the smallest of four whole-share limits:

1. `max_loss_per_trade_inr / (entry - stop)`;
2. `budget * max_position_pct / entry`;
3. `max_order_inr / entry`;
4. available cash after the configured buffer.

The code downloads the public FYERS `NSE_CM.csv` symbol master to
`trader/state/fyers_nse_cm.csv`, refreshing it after one day. It uses the
exact `NSE:SYMBOL-EQ` identifier, tick size, and lot size. If TLS, download,
symbol, tick, or lot validation fails, it produces no order preview.

The generated payload uses FYERS v3 synchronous-order fields with a limit
entry and stop-loss/take-profit offsets. Those offsets are derived from the
plan and must fit the symbol tick. The project has no FYERS paper endpoint or
order connection: `trader/orders.json` is a preview and is never submitted.
The optional legacy weights mode emits unprotected market previews that
trader-risk blocks while `require_stop` is true.

Free Yahoo prices may lag; the broker's own quote and execution rules govern
real fills. A stop can fill worse than its stop price. Not financial advice.

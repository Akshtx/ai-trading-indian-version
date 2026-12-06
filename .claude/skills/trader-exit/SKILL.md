---
name: trader-exit
description: >-
  Plans a stop, target, risk per share, reward-to-risk, and IST flat-by time
  for an NSE cash-equity long before entry. Reads trader/entry.json or a price
  supplied by the user, uses the opening-range midpoint or another explicit
  stop rule, and writes trader/plan.json. It never submits orders. Use after
  trader-entry or when a user asks to plan an NSE trade exit.
argument-hint: "[--stop or-mid|or-low|price:X|pct:X|atr:K] [--target 2R|1R|price:X]"
---

# trader-exit

Sets the exit plan before a trade. A stop is a plan, not a guaranteed fill;
gaps and fast markets can fill beyond it. Long-side plans only.

```bash
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --write
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --stop or-mid --target 1R --write
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --symbol RELIANCE --entry 2500 \
  --or-high 2490 --or-low 2470 --target 2R
python3 "${CLAUDE_SKILL_DIR}/exit.py" show
```

Stops can use the opening-range midpoint/low, a specified price, a percent,
or an ATR multiple from session bars. Targets default to 2R. The planner
refuses a stop at/above entry, a target at/below entry, a non-triggered entry,
or a stop too tight for its configured minimum distance. It rounds displayed
prices to paise; FYERS tick-size alignment is checked later by trader-budget.

`flat_by` defaults to 15:25 IST. The verified NSE calendar has special-session
handling only for 2026; later dates need official verification. `--now`
naive timestamps mean IST. `--offline` can provide chart data for ATR.

Reads `trader/entry.json` and `trader/config.json`; `--write` saves
`trader/plan.json` for the Time Machine, Budget, and Alerts skills. Never
change the user's stop or target to make a plan pass. Education and tooling,
not financial advice.

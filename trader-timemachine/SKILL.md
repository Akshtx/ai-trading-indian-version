---
name: trader-timemachine
description: >-
  Replays an NSE trade plan with simulated and historical 5-minute Yahoo bars
  from the stock's own recent sessions. Reports target-first, stop-first,
  neither, close-price distribution, average R, and the sample size in IST.
  The result is a sensitivity check, not a forecast. Use after trader-exit
  and before trader-budget.
argument-hint: "[plan.json or NSE symbol]"
---

# trader-timemachine

The Time Machine applies the same entry, stop, target, and flat-by rule to
recent completed sessions and Monte Carlo paths. It does not predict the
future and never changes the plan.

```bash
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --write --json
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --seed 19 --replays 10000
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" chart --from trader/timemachine.json
```

By default it reads `trader/plan.json`, downloads one Yahoo chart using the
plan's `.NS` symbol, and writes `trader/timemachine.json` only with `--write`.
`--offline` accepts a saved chart JSON or gzip file. The tool excludes
incomplete sessions and bars, and reports when it has too little usable
history.

All session times are IST: NSE cash hours are 09:15-15:30. Outcomes touching
both stop and target in one bar count as the stop first. A gap through the
stop can lose more than the simulated -1R. Always include the seed, history
count, and limits of the data; never call simulated odds a prediction or a
guaranteed edge. Check news before sizing. Not financial advice.

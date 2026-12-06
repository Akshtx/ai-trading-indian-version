# NSE Day Trader skills

Eleven project-local Claude skills for researching and planning NSE cash-equity
trades. The workflows use bare NSE symbols internally, Yahoo symbols ending in
`.NS`, Indian Standard Time (IST), and Indian rupees (INR). They are analysis
and record-keeping tools, not financial advice or a promise of accurate/live
market data.

The Python scripts use the standard library only. Python 3.8 or newer is
required. They fetch public data from Yahoo Finance and NSE website endpoints;
Yahoo data can be delayed or incomplete, and several NSE website endpoints
used for announcements, results, and disclosures are undocumented and may
change. TLS certificate verification remains enabled.

## Install in this project

The source folders are also installed here as project skills under
`.claude/skills/`. The `trader_common` helper package is copied alongside them
so the standalone scripts can import the shared NSE/IST logic.

```text
.claude/skills/
  trader-alerts/
  trader-analyst/
  trader-broker/
  trader-budget/
  trader-entry/
  trader-exit/
  trader-insider/
  trader-news/
  trader-risk/
  trader-scanner/
  trader-timemachine/
  trader_common/
```

In another Claude Code project, copy the eleven `trader-*` folders and
`trader_common/` into that project's `.claude/skills/`. Skill availability
depends on the Claude Code project configuration; reload the project after
copying if commands do not appear.

## The eleven skills

| Skill | Purpose |
| --- | --- |
| `/trader-scanner` | Builds an NSE EQ-series universe and scans daily setups or opening-range breakouts. |
| `/trader-news` | Checks Yahoo headlines, NSE corporate-announcement metadata, and delayed price moves. |
| `/trader-entry` | Confirms a breakout only after a completed candle closes above its level. |
| `/trader-exit` | Creates a stop, target, risk/reward, and IST flat-by plan. |
| `/trader-timemachine` | Replays a plan against historical bars and simulated paths; results are not forecasts. |
| `/trader-budget` | Sizes whole shares in INR and creates a FYERS request preview. |
| `/trader-risk` | Checks the local order preview against configured limits and records PASS or BLOCK. |
| `/trader-broker` | Displays previews and records user-reported acknowledgments/fills; it cannot submit orders. |
| `/trader-alerts` | Checks delayed price/time alerts and can write prices for the risk check. |
| `/trader-analyst` | Parses available NSE quarterly-results XBRL; refuses to present stale results as current. |
| `/trader-insider` | Reads NSE insider-disclosure metadata and linked XBRL; disclosures may be delayed. |

## Typical workflow

```text
scanner -> news -> entry -> exit -> timemachine -> budget -> risk -> broker preview
alerts: stop, target, and flat-by reminders
analyst / insider: separate research workflows
```

Example commands (run from the project root):

```bash
python3 trader-scanner/scan.py universe
python3 trader-scanner/scan.py daily --symbols RELIANCE,TCS
python3 trader-scanner/scan.py orb --at 10:15
python3 trader-news/news.py --tickers RELIANCE --hours 48
python3 trader-entry/entry.py check RELIANCE --setup orb --write
python3 trader-exit/exit.py plan --stop or-mid --target 1R --write
python3 trader-timemachine/timemachine.py run --write
python3 trader-budget/size.py --write
python3 trader-risk/check.py
python3 trader-broker/ticket.py show
python3 trader-alerts/alerts.py add --from-plan
python3 trader-alerts/alerts.py check
python3 trader-analyst/facts.py RELIANCE
python3 trader-insider/insider.py --tickers RELIANCE
```

Persistent inputs and outputs live under `trader/` (for example
`watchlist.json`, `entry.json`, `plan.json`, `orders.json`, `portfolio.json`,
and `state/`). Copy `trader-budget/config.example.json` to
`trader/config.json` and review every limit before use. Example values are
not personalized recommendations.

## Market and data limitations

- NSE cash-market hours are 09:15-15:30 IST. The shared holiday calendar is
  verified only for 2026. Unknown years fail closed; verify later sessions
  against current official NSE notices before relying on market status.
- Prices and intraday bars come from Yahoo's unofficial chart endpoint. They
  can be delayed, missing, rate-limited, or revised. Confirm critical prices
  with an authoritative source before acting.
- The scanner reads NSE's public security list; this does not guarantee that
  every instrument is tradable or suitable.
- NSE announcement, results, and insider endpoints used by the tools are
  undocumented public website interfaces. Validate the linked filing at NSE.
- The analyst may not have current results. The endpoint recently returned
  records only through 2024-12-31; the tool applies a freshness guard and
  refuses any latest filing older than 200 days rather than describing stale
  filings as current.
- The available NSE MCP is not a dependency of these standalone scripts.
  Its market/status and bhavcopy data do not replace the filing endpoints.
- A backtest or simulation is sensitive to data quality, fills, gaps, and
  assumptions. It is not a forecast or evidence of a profitable strategy.

## Broker safety

The FYERS integration is preview-only. The Budget and Risk skills validate
the public FYERS NSE cash symbol master, tick sizes, lot sizes, and local
payload fields. The Broker skill has no FYERS connection, API credentials,
verified paper endpoint, or order-submission code. A risk `PASS` is a local
check, not broker approval; user acknowledgment only records intent. No
order is placed by this project.

Stop prices are not guaranteed fills. Gaps, liquidity, exchange rules, and
broker behavior can result in larger losses than the planned amount. Verify
positions and orders directly with the broker.

## Tests

Tests use deterministic offline/inline data and do not submit orders:

```bash
python3 -m unittest discover -s tests -v
```

## Files

```text
trader-*/            Eleven skill directories with SKILL.md and Python tools
trader_common/       Shared NSE, IST, filings, FYERS symbol-master, and HTTPS helpers
.claude/skills/      Project-local installed copies plus trader_common/
tests/               Unit tests and offline fixtures
```

MIT license. Original upstream project: [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill).

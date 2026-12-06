---
name: trader-insider
description: >-
  Monitors NSE equity insider-trading disclosures for symbols in the
  watchlist or that the user names. Reads official NSE filing metadata and
  the linked XBRL disclosure, reports the person, reported transaction,
  filing date, trade date, disclosed quantity and value, and alerts once per
  filing ID. Use for questions about recent NSE insider disclosures, not as
  a trade signal.
argument-hint: "[NSE symbols]"
---

# trader-insider

This tool monitors public insider-trading disclosures published by NSE.
India has a different disclosure regime; these filings are not a record of
politicians' personal trades.
Disclosures may arrive after the transaction and must not be presented as
real-time activity or evidence of inside information.

The tool reads NSE's public insider-filings endpoint and the linked NSE XBRL
attachment. These website endpoints are **undocumented** and may change or be
unavailable. The verified NSE MCP available to this project does not expose
insider filings. Each result includes the NSE filing URL so it can be checked.

```bash
python3 "${CLAUDE_SKILL_DIR}/insider.py" --tickers RELIANCE SBIN
python3 "${CLAUDE_SKILL_DIR}/insider.py" --tickers RELIANCE --json --dry-run
```

By default, the tool checks the symbols in `trader/watchlist.json`,
`trader/plan.json`, and `trader/portfolio.json`, and stores seen application
IDs in `trader/state/insider.json`. `--since-days` limits the first check;
`--dry-run` does not write state. For offline use, provide
`--offline DIR` containing `insider-filings-SYMBOL.json` and
`insider-xbrl-APPID.xml` files.

## What it reports

- NSE symbol and company, filing/application ID, person and disclosed
  category, reported transaction and instrument.
- Disclosed quantity, transaction value when present, trade-date range,
  filing date, regulation, and filing source URL.
- Whether the symbol is already in the user's portfolio.
- The observed difference between filing and transaction dates when both
  are available. This is informational; the tool does not determine legal
  compliance or infer intent.

## Limits and safety

- Only NSE equity filings are queried. BSE-only symbols and other segments
  are not supported.
- Missing XBRL fields remain unavailable; the tool does not infer a buy/sell
  from a missing or ambiguous transaction type.
- These are public disclosures, not recommendations or trading signals.
- This tool never creates or places orders.

Education and tooling, not financial advice.

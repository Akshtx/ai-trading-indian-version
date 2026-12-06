---
name: trader-analyst
description: >-
  Reads NSE quarterly financial-result XBRL filings for Indian listed
  companies and compares reported revenue, profit, EPS, and available
  margins with prior periods. Use when asked what changed in a company's
  latest NSE-filed results or whether reported growth is continuing.
argument-hint: "[NSE symbols]"
---

# trader-analyst

This tool reads Indian company financial results listed on NSE and extracts
reported XBRL facts. It is not a stock recommendation and does not forecast
future performance.

```bash
python3 "${CLAUDE_SKILL_DIR}/facts.py" RELIANCE
python3 "${CLAUDE_SKILL_DIR}/facts.py" RELIANCE SBIN --quarters 8
python3 "${CLAUDE_SKILL_DIR}/facts.py" RELIANCE --json
python3 "${CLAUDE_SKILL_DIR}/facts.py" RELIANCE --metrics trader/metrics.json
```

The analyst uses NSE's public quarterly financial-results and linked XBRL
endpoints. These endpoints are used by NSE's website but are **undocumented**
and may change or become unavailable. The verified NSE MCP available to this
project does not expose structured company financial results. Each output
includes the filing source so the reported values can be checked.

## What it reports

- Quarter end and reported period, plus the selected consolidation basis.
- Revenue, net profit, and basic/diluted EPS when the filing contains those
  facts; gross and operating margins only when their explicit facts exist.
- Year-over-year comparisons only when a matching prior-year quarter is
  available.
- Trailing-four-quarter totals only when four same-basis, consecutive
  quarterly filings cover a complete year.
- INR values; reported amounts are not converted into another currency.

## Interpretation rules

- Consolidated and standalone filings are never combined. Consolidated is
  preferred when NSE provides it; otherwise the report labels standalone or
  unidentified basis.
- Missing, ambiguous, or unsupported XBRL facts remain unavailable. The
  tool does not infer an operating margin from a different metric or derive
  an unreported quarter.
- XBRL tag coverage differs among companies and filing formats. Read the
  linked filing when a metric is missing or surprising.
- A prior-period filing can be revised. Filing dates and source URLs should
  be checked before interpreting changes.
- NSE's public endpoints are undocumented; failures or stale results must be
  surfaced, not silently replaced with secondary sources.
- The endpoint recently returned records only through 2024-12-31. The live
  workflow rejects a latest filing older than 200 days, so it may refuse to
  provide a current-results analysis until NSE publishes an accessible newer
  record. Do not remove that freshness guard or describe old results as current.

For offline tests, `--offline DIR` reads
`financial-results-SYMBOL.json` and `xbrl-SEQ.xml` files. This tool only
analyzes filings and never places orders.

Education and tooling, not financial advice.

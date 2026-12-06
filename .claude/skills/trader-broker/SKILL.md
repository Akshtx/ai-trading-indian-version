---
name: trader-broker
description: >-
  Reviews preview-only FYERS NSE cash-equity payloads, checks today's local
  trader-risk fingerprint, records an explicit one-order acknowledgment, and
  can log user-reported fills and outcomes. It has no FYERS connector or
  verified paper endpoint and never submits orders. Use to review a preview,
  record a manual fill, or prepare a flatten preview.
argument-hint: "[order number]"
---

# trader-broker

This is a ticket and ledger, not an order executor. It never authenticates
with FYERS, sends an API request, or places a trade. A local risk PASS and a
user acknowledgment do not submit anything.

```bash
python3 "${CLAUDE_SKILL_DIR}/ticket.py" show
python3 "${CLAUDE_SKILL_DIR}/ticket.py" approve --index 1 --reply "yes"
python3 "${CLAUDE_SKILL_DIR}/ticket.py" flatten --symbol RELIANCE --qty 10
python3 "${CLAUDE_SKILL_DIR}/ticket.py" fill --symbol RELIANCE --side buy --qty 10 --price 2500
python3 "${CLAUDE_SKILL_DIR}/ticket.py" log
```

The ticket shows exact FYERS v3 request fields plus plan/risk notes, omitting
those local notes from the payload. `approve` records the user's exact
unconditional yes for one order; it is only an acknowledgment. `result`
records an externally reported result and `fill` updates the local portfolio.
Those are user-supplied records, not broker-verified facts.

`flatten` creates a preview for the held whole-share quantity. Confirm the
actual FYERS position manually, run trader-risk, and review the payload. This
project cannot cancel attached orders or ensure the position is flat.

State is in `trader/state/broker.json`; fills update
`trader/portfolio.json`. Timestamps use IST. Never ask for or store broker
credentials. Do not claim that a preview, acknowledgment, or local PASS
placed or filled an order. Not financial advice.

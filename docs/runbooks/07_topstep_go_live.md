# 07 — Going live on TopStep

**DO NOT DEPLOY Step-3 code to a live TopStep account.** Live broker
adapters (Tradovate / Rithmic / NinjaTrader) ship in Step 4.

## Promotion checklist (Step 4, documented now)

1. **Green test suite** — `pytest tests/` across unit + integration + e2e + backtest.
2. **Green coverage** — every `risk/topstep_rules/*` module at 100%.
3. **Backtest gates passed** on the target strategy:
   - Sharpe ≥ 1.0 on >= 6 months of 1-min bars.
   - Zero TDD / MLL breaches in the backtest.
   - Consistency max-day share ≤ 40% of cumulative profit.
4. **Walk-forward validation** — `backtesting/walk_forward.py` (Step 4) across rolling 3-month windows, no window breaches.
5. **Paper-forward test** — 2 weeks minimum on a live market feed using the paper simulator.
6. **API-key vault sealed** — broker creds stored via `POST /vault/keys` through the UI; they are AES-256-GCM encrypted at rest.
7. **Pre-flight checklist** (hard-gated by the orchestrator before the first live order):
   - [ ] `TOPSTEP_ACCOUNT_PHASE` matches the real account phase.
   - [ ] TDD floor in the ledger matches the real account floor (± $1).
   - [ ] Kill-switch ARMED and reachable via `POST /risk/kill-switch/trip`.
   - [ ] News blackout windows loaded for the next 7 days.
   - [ ] EOD flat worker scheduled and verified.
   - [ ] Last 20 audit events show no stale warnings.
8. **First live day** — 1 contract max on the most liquid instrument (MES / MNQ). Kill switch at the ready.

## Compliance non-negotiables

* Every order hits `PreTradeSimulator` before the broker call. No exceptions.
* Every fill → audit log. Every kill-switch trip → audit log. Every risk veto → audit log.
* TDD ledger persisted to Postgres (prod). A process restart MUST restore exact state (verified in Step 4 DB migration tests).
* Kill-switch reset requires MFA TOTP from the on-file admin user.
* `.env` never committed. `.gitignore` enforces this + pre-commit `detect-secrets` catches slips.

## Emergency

See `08_incident_response.md` and `05_emergency_kill_switch.md`.

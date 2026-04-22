# 04 — Going live on TopStep

**Status:** **DO NOT DEPLOY Step-2 code to a live TopStep account.** Live
adapters (Tradovate, Rithmic, NinjaTrader bridge) and the live orchestrator
ship in Step 3. This runbook documents the promotion path so the ground is
prepared.

## Promotion path (Step 3, documented now)

1. **Verify backtest metrics.** At minimum:
   - Sharpe ≥ 1.0 on the target symbol + timeframe.
   - Max drawdown < 50% of TDD amount.
   - Zero TDD breaches and zero MLL breaches across the backtest.
   - Consistency score ≤ 40% (max-day share of cumulative profits).

2. **Walk-forward validation.** Rolling 3-month windows across ≥ 12 months
   of 1-min bars. No window may breach TopStep rules. (`backtesting/walk_forward.py` - Step 3).

3. **Paper-forward test.** Minimum 2 weeks on a live feed using
   `BrokerSimulator` wired to the live WS (Step 3).

4. **Credential provisioning.** `.env` holds the Tradovate / Rithmic keys.
   The TOPSTEPX / TOPSTEP_ACCOUNT_ID is set **read-only** for the live day.

5. **Pre-flight checklist** (hard-gated by the orchestrator before the first
   live order):
   - [ ] `TOPSTEP_ACCOUNT_PHASE` matches the real account phase.
   - [ ] TDD floor in the ledger matches the real account floor (± $1).
   - [ ] Kill-switch ARMED and reachable via RPC `/killswitch` command.
   - [ ] News blackout windows loaded for the coming 7 days.
   - [ ] EOD flat worker scheduled and verified.
   - [ ] Last 20 audit events show no stale warnings.
   - [ ] Persona profile matches the operator's stated risk tolerance.

6. **First day:** 1-contract max on the most liquid instrument (MES / MNQ).
   Kill switch is your friend. Audit log is your friend. `/pause` is your
   friend.

## Compliance (hard)

- Every order goes through `PreTradeSimulator`. No exceptions.
- Every fill is written to the audit log. No exceptions.
- TDD ledger is persisted to SQLite (dev) or Postgres (prod). A process
  restart must restore the exact state.
- Kill-switch reset requires MFA.
- No hard-coded credentials. `.env` only. `.gitignore` must include `.env`.
- News blackout: new entries are BLOCKED in the window; existing positions
  are NOT auto-flattened. Operator carries or flattens manually.

## Emergency

See `05_emergency_kill_switch.md`.

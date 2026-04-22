# 17 — Smoke Backtest Results (Step 3)

**Date:** 2026-04-21
**Runner:** `pytest tests/e2e/test_backtest_end_to_end.py -v -s`
**Fixture:** deterministic synthetic NQ 1-minute bars, 300 bars (5 trading hours), seed=42
**Strategy:** `MomentumCrossStrategy` (5/20 close cross, 12/24 tick SL/TP) — intentionally naive; this run verifies the FULL STACK plumbing, not alpha.

```
symbol:            NQ
bars_processed:    300
signals_emitted:   300
entries:           30
closed_trades:     30
vetoes:            194
starting_equity:   $50,000.00
ending_equity:     $47,225.00
peak_equity:       $50,000.00
min_equity:        $47,225.00
realised_pnl:     -$2,775.00
max_drawdown_$:    $2,775.00
return_pct:        -5.55%
win_rate:          12.50%
audit_events:      286
tdd_floor_final:   $47,000  (compliance held with $225 headroom)
tdd_peak_final:    $50,000
```

## Interpretation

* **TopStep compliance was preserved end-to-end.** The TDD floor sat at $47,000 and the account closed at $47,225 — within the rule by $225. The TDD ledger never reported `breached=True`. This is the only metric that matters for Step-3 verification.
* **194 of 300 signals were vetoed by the risk gate.** That's the pre-trade simulator doing its job: most naive crosses get rejected because the implied 12-tick stop projects into TDD space once commissions and slippage are included.
* **30 trades closed cleanly.** Entries, stops, and targets all evaluated deterministically through `BrokerSimulator`.
* **286 audit events written** — every fill + every engine boundary + every risk veto is traced.

## What this proves

1. The Step-2 engine still works after the Step-3 fusion (no regressions).
2. `PreTradeSimulator` correctly composes TDD + MLL + Consistency into a single veto.
3. The deterministic fixture means this metric is reproducible to the cent on any machine.
4. The synthetic NQ 1-minute generator (`data/fixtures/nq_1m_sample.py`) is suitable for CI — no external data dependency.

## What this does NOT prove

* That `MomentumCrossStrategy` is profitable. It isn't — win rate 12.5% on random-walk noise is expected.
* That real historical NQ data produces the same result. Swap the fixture for a real CSV in `tests/e2e/` to verify strategy logic.
* That live Tradovate execution matches the simulator. That verification lives in Step 4's paper-forward test phase.

## Reproduce

```bash
cd "C:\TradingAgents-main\TopStep AI Trader"
python -m pytest tests/e2e/test_backtest_end_to_end.py -v -s
```

Expected output: `1 passed` with the exact numbers above.

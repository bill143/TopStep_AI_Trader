# System Architecture

**Status:** Step 2 complete - core engine + risk stack + end-to-end backtest
ship. Live adapters, DRL agents, Kronos inference, Hyperopt, RPC controller:
Step 3.

---

## 1. Layered overview

```
┌───────────────────────────────────────────────────────────────────┐
│  OBSERVABILITY                                                     │
│  structured logs · JSONL audit (compliance/topstep_audit_log.py)  │
│  daily report · RPC controller (S3)                                │
└───────────────────────────────────────────────────────────────────┘
         ▲
         │
┌────────┴──────────────────────────────────────────────────────────┐
│  CONFIG                                                            │
│  config/symbols/      ·  config/schedules/  ·  config/strategies/ │
│  config/accounts/     ·  config/topstep_compliance.yaml           │
│  Pydantic-validated on load                                        │
└───────────────────────────────────────────────────────────────────┘
         ▲
         │
┌────────┴──────────────────────────────────────────────────────────┐
│  LIVE ORCHESTRATOR (Step 3)                                        │
│  state_manager · reconciliation · scheduler                        │
└───────────────────────────────────────────────────────────────────┘
         ▲
         │
┌────────┴──────────────────────────────────────────────────────────┐
│  ENGINE (backtest ✓  / live S3)                                   │
│  event_bus · _run_candle(bar) · deterministic order               │
└─┬──────────┬──────────┬──────────┬──────────┬────────────────────┘
  │          │          │          │          │
  ▼          ▼          ▼          ▼          ▼
┌─────┐ ┌─────┐ ┌──────────┐ ┌──────────────┐ ┌───────────────┐
│DATA │ │ML   │ │STRATEGY  │ │RISK (SUPREME)│ │EXECUTION      │
│feeds│ │DRL  │ │base +    │ │TDD · MLL ·   │ │paper sim ✓    │
│cache│ │Kr   │ │adapters  │ │Consistency · │ │Tradovate S3   │
│inst.│ │FrA  │ │          │ │Phase sizer · │ │Rithmic S3     │
│     │ │ens. │ │          │ │Kill-switch · │ │NT bridge S3   │
│     │ │     │ │          │ │Pre-trade sim │ │Synth OCO ✓    │
└─────┘ └─────┘ └──────────┘ └──────────────┘ └───────────────┘
```

✓ = shipped, S3 = scoped for Step 3.

## 2. Data-flow (one bar, backtest mode)

```
CSV feed ➝ Bar
           │
           ▼
     BacktestEngine.run()
           │
           ├─ broker.on_bar(bar)           ➝ evaluate SL/TP fills
           ├─ tdd.update_equity(equity)    ➝ trailing-drawdown ledger tick
           ├─ peak/drawdown tracking
           ├─ kill_switch.orders_blocked? ─(yes)─▶ skip entry attempts
           │
           ├─ strategy.on_candle(ctx)      ➝ Signal (HOLD | ENTER_* | EXIT)
           │
           ├─ if ENTER_*:
           │     sizer.size(req)            ➝ SizeDecision (contracts)
           │     pre_trade.check(proposal)  ➝ PreTradeVerdict
           │     if approved & confirm_entry:
           │         broker.submit_entry(...) ➝ Fill(ENTRY)
           │
           ├─ if EXIT and open position:
           │     broker.manual_exit(...)     ➝ Fill(MANUAL_EXIT)
           │
           └─ every fill emitted on event_bus + appended to audit_log
```

## 3. Module responsibilities

| Module | Responsibility |
|---|---|
| `app/core/engine.py` | Event loop; wires strategy → risk → execution. |
| `app/core/event_bus.py` | Synchronous pub/sub. Thread-safe. |
| `app/core/strategy_base.py` | Base class + hooks + ComposedStrategy helper. |
| `app/core/pre_trade_simulator.py` | Worst-case equity projection vs TDD/MLL/Consistency. |
| `risk/topstep_rules/` | TDD ledger (SQLite-persisted), MLL guard, Consistency rule. |
| `risk/position_sizing/` | Phase sizer, min-stop clamp, Kelly fraction. |
| `risk/kill_switch/` | Unified kill-switch with MFA-gated reset. |
| `risk/compliance/` | News blackout, EOD flat worker. |
| `risk/personas/` | Lewis / Damian / Joe profiles + selector. |
| `execution/order_primitives/` | Synthetic OCO (cancel-before-flatten). |
| `execution/paper/` | Deterministic backtest broker. |
| `execution/topstepx/` | JWT refresh worker (Step 1). |
| `data/instruments/` | Decimal tick math, instrument catalog (YAML-driven). |
| `data/feeds/` | Stale-bar guard, CSV feed, timeframe synthesis. |
| `data/cache/` | Yahoo bar cache. Parquet cache in Step 3. |
| `data/fixtures/` | Deterministic NQ 1-min generator for hermetic tests. |
| `ml/reviewer/` | Claude Haiku strategy + backtest reviewer. |
| `backtesting/sweep/` | Max-Effort parameter grid runner. |
| `compliance/` | Append-only audit log. |

## 4. Risk supremacy

The supremacy invariant: **no broker call originates without passing the
pre-trade simulator AND all enclosing risk gates.**

Order of checks (top short-circuits bottom):

```
kill-switch state                 (latched? → block)
news blackout                     (inside window? → block)  [Step 1 module, wired in S3]
EOD proximity                     (session close soon? → block)
phase sizer bounds                (over phase cap? → block or reduce)
pre-trade simulator               (projected stop breaches TDD/MLL/Consistency? → block)
min-stop clamp                    (requested stop too tight? → clamp up)
synthetic OCO attached            (bracket sets alongside entry)
```

## 5. License policy

- Internal code: project-owned.
- FinRL / jesse / Kronos code patterns ported clean-room with attribution
  (MIT → compatible).
- backtrader / freqtrade are **never imported or copied** by default - they
  are GPL-3. If a future adapter imports them, the adapter module is isolated
  in its own GPL-aware subpackage documented in `docs/architecture/LICENSE_POLICY.md` (Step 3).

## 6. Clocks and determinism

- Everything time-sensitive accepts an injectable clock (`datetime` callable
  or `monotonic` callable).
- Backtest mode uses a synthetic clock driven by bar timestamps.
- Live mode (S3) uses wall-clock + monotonic for JWT refresh and scheduler.

## 7. Test architecture

- Unit tests hermetic, <1s per module.
- E2E test exercises every shipped layer on a deterministic 300-bar fixture.
- Every risk rule at **100 % coverage**.
- Coverage reported via `pytest --cov`; CI wiring is Step 3.

## 8. Extension points (Step 3 roadmap)

1. Live broker adapters: `execution/tradovate/`, `execution/rithmic/`,
   `execution/ninjatrader/` (all conform to `IOrderService` Protocol).
2. Data feeds: `data/feeds/tradovate_feed.py`, `data/feeds/rithmic_feed.py`.
3. DRL agents: `ml/agents/*` (FinRL clean-room ports).
4. Kronos forecasting: `ml/forecasting/*`.
5. FreqAI-pattern pipeline: `ml/freqai/*`.
6. Ensemble meta-controller: `ml/ensemble/meta_controller.py`.
7. Hyperopt over strategy params: `backtesting/hyperopt/optuna_runner.py`.
8. Walk-forward + Monte Carlo: `backtesting/walk_forward.py`, `monte_carlo.py`.
9. RPC controller: `app/api/rpc_controller.py`.
10. Plotly tearsheet: `backtesting/plot/plotly_tearsheet.py`.

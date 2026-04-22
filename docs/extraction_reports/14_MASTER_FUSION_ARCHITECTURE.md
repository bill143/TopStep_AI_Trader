# 14 — MASTER FUSION ARCHITECTURE

**Project:** TopStep AI Trader
**Scope:** fuse the Step-1 TopStep compliance stack with the top-10 patterns from FinRL, Jesse, Backtrader, Freqtrade, Kronos into one coherent architecture.
**License posture (critical):**

| Source | License | Copy? | Integration mode |
|---|---|---|---|
| Step 1 (own code) | project-internal | - | direct |
| FinRL | MIT | ✅ | clean-room port with attribution |
| Jesse | MIT | ✅ | clean-room port with attribution |
| Backtrader | **GPL-3** | ❌ | runtime dep OR clean-room design ref |
| Freqtrade | **GPL-3** | ❌ | runtime dep OR clean-room design ref |
| Kronos | MIT (code) / HF (weights) | ✅ code; weights **runtime-lazy** | clean-room port + HF loader |

GPL is the headline constraint. Every feature we want from backtrader or freqtrade is **reimplemented clean-room** or **consumed through pip** — never copied into the tree.

---

## System diagram (ASCII)

```
                      ┌─────────────────────────────────────────────┐
                      │          RPC CONTROLLER (Telegram/REST)     │
                      └──────────────────┬──────────────────────────┘
                                         │
 ┌───────────────────────────────────────▼───────────────────────────────────────┐
 │                            LIVE ORCHESTRATOR                                   │
 │   state manager · reconciliation · health checks · scheduler                    │
 └───────────────────────────────────────┬───────────────────────────────────────┘
                                         │ CandleEvent
 ┌───────────────────────────────────────▼───────────────────────────────────────┐
 │                   EVENT BUS · ENGINE (backtest OR live)                         │
 │   one _run_candle(candle) path · ordering: data → strategy → risk → exec       │
 └─────────┬─────────────────────┬──────────────────┬────────────────┬────────────┘
           │                     │                  │                │
 ┌─────────▼────────┐ ┌──────────▼────────┐ ┌───────▼──────┐ ┌───────▼──────────┐
 │    DATA LAYER    │ │    ML / AI LAYER   │ │   STRATEGY   │ │    RISK (SUP.)   │
 │ feeds + cache +  │ │ DRL agents (FinRL) │ │    LAYER     │ │ TDD ledger +     │
 │ instruments +    │ │ Kronos forecasts   │ │ StrategyBase │ │ MLL + Consist. + │
 │ stale-bar +      │ │ FreqAI pipeline    │ │  + adapters  │ │ Phase sizer +    │
 │ timeframe synth  │ │ Ensemble meta      │ │ (Jesse-shape)│ │ Kill switch      │
 └──────────────────┘ └────────────────────┘ └──────────────┘ └──────┬───────────┘
                                                                      │ vetoed/ok
                                                       ┌──────────────▼───────────┐
                                                       │    EXECUTION LAYER       │
                                                       │ Paper sim · Tradovate ·  │
                                                       │ Rithmic · NT bridge      │
                                                       │ OrderRouter · Synth OCO  │
                                                       └──────────────────────────┘

           ┌─────────────────────────────────────────────────────────┐
           │  OBSERVABILITY: structured logs · metrics · TS audit    │
           └─────────────────────────────────────────────────────────┘

           ┌─────────────────────────────────────────────────────────┐
           │  CONFIG SYSTEM: accounts · symbols · strategies · risk  │
           │  (all Pydantic-validated YAML; live-reload for strategy)│
           └─────────────────────────────────────────────────────────┘
```

---

## A. Unified Engine Layer

- **Backtest engine:** clean-room event-driven engine inspired by Cerebro's design (pattern, not code). Lives at `app/core/engine.py` → `BacktestEngine`.
- **Live engine:** `LiveEngine` in the same file, sharing `_run_candle(candle)` with backtest — the Jesse "parity" pattern.
- **Event bus:** lightweight pub/sub at `app/core/event_bus.py`. Modules subscribe to `on_candle`, `on_fill`, `on_position_open`, `on_position_close`, `on_risk_alert`, `on_kill_switch`.
- **Scheduler:** `app/core/scheduler.py` runs the EOD flat worker, token refresh, daily report — the same scheduler in backtest (synthetic clock) and live (real clock).

**Key invariant:** backtest and live differ only in the **time driver** and the **broker**. Strategies, risk, and ML agents are identical.

## B. Strategy Layer (polymorphic)

- **Base class:** `app/core/strategy_base.py` → `StrategyBase` with Jesse-shaped hooks (`on_candle`, `should_long`, `should_short`, `go_long`, `go_short`, `go_flat`, `on_open_position`, `on_close_position`, `on_stop_loss`, `on_take_profit`) and Freqtrade's veto hooks (`confirm_trade_entry`, `confirm_trade_exit`).
- **Adapters** under `strategies/_adapters/`:
  - `jesse_adapter.py` — re-skins a Jesse-style strategy on top of `StrategyBase`.
  - `backtrader_adapter.py` — talks to an imported `backtrader` via `import backtrader as bt` at runtime. GPL isolation: our adapter code stays ours; backtrader is invoked via its public API.
  - `freqtrade_adapter.py` — optional runtime-dep shim; same isolation pattern.
  - `finrl_adapter.py` — wraps an `ml/agents/*` DRL agent as a `StrategyBase`. Calls `agent.predict(obs)` in `on_candle` and converts continuous action → discrete `go_long/go_short/go_flat`.
  - `kronos_adapter.py` — wraps `ml/forecasting/kronos_inference.py` forecasts as entry signals (e.g. long when 15-bar horizon median ≥ entry + N ticks AND CI width < threshold).

**Every adapter exposes the same `generate_signal → position_size → risk_check → on_fill` lifecycle.**

## C. AI / ML Layer

```
ml/
├── agents/                  (FinRL DRL wrappers)
│   ├── drl_agent.py         (PPO/A2C/SAC/TD3 over our FuturesTradingEnv)
│   └── reward_shapers.py    (TDD-penalty + consistency-penalty rewards)
├── envs/                    (Gym envs for futures)
│   ├── futures_trading_env.py
│   └── portfolio_futures_env.py
├── forecasting/             (Kronos)
│   ├── kronos_model.py
│   ├── kronos_inference.py
│   ├── tokenizer.py
│   ├── preprocess.py
│   └── finetune_*.py
├── freqai/                  (per-symbol ML pipeline)
│   ├── pipeline.py
│   ├── feature_kitchen.py
│   └── retrainer.py
├── features/                (shared feature engineering)
│   ├── indicators/          (port of subset of Jesse's indicator lib)
│   ├── feature_engineer.py  (FinRL-style panel pipeline)
│   ├── turbulence.py
│   └── panel_to_array.py
├── ensemble/                (meta-controller)
│   └── meta_controller.py   (weighted fuse of DRL + Kronos + rule signals, confidence-gated)
└── reviewer/                (Step 1: LLM strategy + backtest reviewer)
```

**Meta-controller rule:** if Kronos CI width > threshold OR turbulence > threshold → downweight DRL vote; if ensemble confidence < threshold → emit HOLD. Never overrides risk-engine veto.

## D. Risk Engine (SUPREME)

Order of checks, top to bottom — any FAIL short-circuits:

```
1. Kill-switch state                (Step 1: UnifiedKillSwitch)
2. News blackout                    (Step 1: NewsBlackoutService)
3. EOD proximity                    (Step 1: EodFlatWorker - blocks new entries in window)
4. Phase sizer bounds               (Step 1: PhaseAwareSizer)
5. Freqtrade-pattern protections    (Step 3 clean-room)
     a. StoplossGuard
     b. MaxDrawdownProtection
     c. CooldownPeriod
6. Pre-trade simulator              (Step 2 Phase 4 - composes Step 1 rules)
     a. Project equity at proposed stop-loss
     b. Check against TDD floor
     c. Check against MLL floor
     d. Check consistency-rule projection
7. Min-stop clamp                    (Step 1: MinStopClamp)
8. Synthetic OCO setup               (Step 1: SyntheticOCO)
```

If any step vetoes, the signal is logged to the audit trail and the execution layer never sees it.

The **Pre-Trade Simulator** is new in Step 2:

```python
# app/core/pre_trade_simulator.py
class PreTradeSimulator:
    def would_breach(signal, current_state) -> VetoDecision
```

It projects the worst-case equity (fill at entry, stop hits immediately, commission + slippage) and runs it through the Step-1 `TrailingDrawdownLedger.snapshot()` and `LifetimeMllGuard.evaluate(projected_equity)` mentally — i.e. without persisting.

## E. Execution Layer

```
execution/
├── order_primitives/         (Step 1: SyntheticOCO)
├── order_router.py           (spread/latency-aware routing - Step 3)
├── positions.py              (position model with partial TP/SL - Step 3)
├── paper/
│   ├── simulator.py          (clean-room backtest broker - Step 2 Phase 4 MVP)
│   └── commissions.py        (CME futures commission schedules - Step 3)
├── tradovate/                (primary live adapter - Step 3)
├── rithmic/                  (optional - Step 3)
├── ninjatrader/              (bridge - Step 3)
└── topstepx/                 (Step 1: JWT refresh worker, placeholder for broker client)
```

All adapters implement the same `IOrderService` Protocol. Paper sim is first-class — every live adapter must pass the same test vector the paper sim passes.

## F. Data Layer

```
data/
├── feeds/                    (Step 1: stale_bar_guard, timeframe_synthesis)
│   ├── tradovate_feed.py     (Step 3)
│   ├── rithmic_feed.py       (Step 3)
│   ├── csv_feed.py           (Step 2 Phase 4 - for backtest)
│   └── databento_feed.py     (Step 3 optional)
├── cache/
│   ├── yahoo_bar_cache.py    (Step 1)
│   ├── parquet_cache.py      (Step 3 - Parquet via pyarrow + DuckDB for queries)
│   └── candle_ring.py        (Step 3 - ring buffer per symbol/TF)
└── instruments/              (Step 1: decimal_tick_math, instrument_catalog)
```

## G. Backtesting & Optimization

```
backtesting/
├── cerebro_runner.py         (Step 2 Phase 4 - clean-room event engine driver)
├── sweep/                    (Step 1: max_effort_grid)
├── hyperopt/
│   ├── optuna_runner.py      (Step 3 - Freqtrade-pattern, Optuna backend)
│   └── loss/                 (Sharpe-adjusted-TDD et al.)
├── walk_forward.py           (Step 3 - purged K-fold rolls)
├── monte_carlo.py            (Step 3 - bootstrap resampling on trade list)
├── metrics/
│   └── performance.py        (Step 3 - Sharpe/Sortino/Calmar/PF/Exp + TopStep-specific)
└── plot/
    └── plotly_tearsheet.py   (Step 3 - interactive HTML output)
```

## H. Observability

- **Structured logging:** stdlib `logging` + JSON formatter; drop into loguru if/when operator wants.
- **Audit log:** `compliance/topstep_audit_log.py` writes every risk veto, every fill, every kill-switch trip to an append-only JSONL file.
- **Daily report:** `compliance/daily_report.py` emits an end-of-day summary (realised P&L, TDD headroom, MLL headroom, consistency score, rule breaches, kill-switch trips).
- **RPC controller (Step 3):** `app/api/rpc_controller.py` — Telegram + Discord + REST; commands include `/status`, `/profit`, `/performance`, `/tdd`, `/mll`, `/killswitch`, `/pause`, `/resume`.
- **Sentry:** optional; wired through `app/core/observability.py` if `SENTRY_DSN` is set.

## I. Configuration System

```
config/
├── accounts/                 (per-account YAML: phase, starting balance, TDD, MLL)
├── symbols/                  (Step 1: topstep_instruments.yaml)
├── strategies/               (per-strategy params)
├── risk/                     (per-phase rule overrides)
├── schedules/                (Step 1: news_events.yaml, session_close.yaml)
└── topstep_compliance.yaml   (Step 1: master phase → rule binding)
```

All YAMLs validated by Pydantic models at load-time; failures abort startup rather than surface at first trade.

---

## Dependency conflict resolution

| Library | Used by | Version | Conflict? | Resolution |
|---|---|---|---|---|
| numpy | FinRL, jesse, freqtrade, Kronos | >=1.26 | none | pin >=1.26 in our reqs |
| pandas | all | 2.x | jesse~2.2.3, freqtrade==3.x — mild | pin >=2.2,<3 (skip freqtrade edge) |
| torch | FinRL (SB3/ElegantRL), Kronos, freqtrade (FreqAI-RL) | >=2.0 | none | pin >=2.0 |
| scipy, statsmodels | jesse, freqtrade | mod | none | pin >= reasonable |
| gymnasium | FinRL | latest | only FinRL | opt-in for ML layer |
| optuna | jesse, freqtrade | ~4.x | none | pin ~=4.2 |
| stable-baselines3 | FinRL | >=2 | single user | pin >=2 |
| huggingface_hub | Kronos | 0.33.x | single user | pin >=0.33 |
| SQLAlchemy | freqtrade only | 2.x | we don't use freqtrade as lib | skip |
| peewee | jesse only | 3.x | we don't use jesse as lib | skip (we port patterns, not the app) |
| ta-lib (native) | freqtrade | - | Windows pip is flaky | use `pandas_ta` fallback; ta-lib optional |
| backtrader | Backtrader | - | GPL copy-blocked | **do not install by default** |
| freqtrade | Freqtrade | - | GPL copy-blocked | **do not install by default** |

## Risks & open questions

1. **Kronos weights licence:** must be audited before first inference call. If the HF model card shows a restrictive term, the ensemble meta-controller drops Kronos voting until cleared.
2. **GPU availability:** DRL agents + Kronos fine-tune need CUDA. Default stance: CPU-only inference (fine), GPU-recommended for training (documented).
3. **Live Tradovate integration:** requires a TopStepX/Tradovate account with API access. No automatic fallback to a public WS — operator must provision creds.
4. **Walk-forward analysis:** requires at least 18 months of per-symbol 1-min data. Operator must supply historic data or add a Databento/Polygon sub.
5. **GPL contamination risk:** the moment we `import backtrader` from inside our tree, our user-side glue code runs against GPL library code. The glue file stays ours; backtrader stays GPL; there is no viral linking through public API use. We document this posture in `docs/architecture/LICENSE_POLICY.md` (Step 3).

---

## Step 2 Phase 4 scope (this session)

Given the size of the target architecture above, the HONEST deliverable for **this session** is:

1. `app/core/event_bus.py` (clean-room)
2. `app/core/strategy_base.py` (clean-room)
3. `app/core/engine.py` — minimal `BacktestEngine` (clean-room)
4. `app/core/pre_trade_simulator.py` — composes Step 1 rules
5. `risk/position_sizing/kelly_fraction.py` (clean-room sizer)
6. `compliance/topstep_audit_log.py` (clean-room JSONL writer)
7. `execution/paper/simulator.py` — minimal broker sim for backtest end-to-end
8. `data/feeds/csv_feed.py` — CSV bar feed
9. `data/fixtures/nq_1m_sample.py` — synthetic NQ 1-min OHLCV generator (deterministic)
10. `tests/e2e/test_backtest_end_to_end.py` — a real backtest that exercises all layers
11. Updated `requirements.txt` with no new GPL deps
12. Phase 5 docs + runbooks + `99_STEP2_COMPLETE.md`

Everything else (Tradovate client, FinRL agents, Kronos inference, Hyperopt runner, full protections stack, RPC controller, plotly tearsheet) is **explicitly scoped to Step 3**, with the target file paths documented above and in `99_STEP2_COMPLETE.md`.

**Quality floor:** still no stubs, no placeholder logic, no TODO markers. Modules I ship are production-grade. Modules I don't ship are listed as Step-3 scope rather than half-written.

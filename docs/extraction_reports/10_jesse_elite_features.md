# 10 — Jesse Elite Features (top 10)

**Source licence:** MIT ✅ copy-able with attribution.

---

## 1. Strategy base class with rich event hooks

- **Source:** `jesse/strategies/Strategy.py`.
- **Essence:** `class Strategy` with hooks: `should_long / should_short`, `go_long / go_short / go_flat`, `update_position`, `on_open_position`, `on_close_position`, `on_stop_loss`, `on_take_profit`, `on_increased_position`, `on_reduced_position`, `on_cancel`, `before`, `after`.
- **Destination:** `app/core/strategy_base.py` (composed with adapter layer from Phase 3-B).
- **Adaptation:** shrink surface to hooks we actually need for futures; keep `on_open_position`, `on_close_position`, `on_stop_loss`, `on_take_profit`, `before_candle`, `after_candle`. All hooks receive a `Context` object holding the candle, active position, and risk snapshot.
- **Licence:** MIT.

## 2. Routes + data_routes config

- **Source:** `jesse/routes/__init__.py`.
- **Essence:** declarative mapping `(exchange, symbol, timeframe, Strategy)`; `data_routes` subscribes strategies to additional feeds without making them the primary route.
- **Destination:** `config/strategies/*.yaml` + `app/core/route_registry.py`.
- **Adaptation:** replace Python-module routes with YAML + Pydantic; live reload via file-watcher.
- **Licence:** MIT.

## 3. 150+ indicator library (numba-accelerated)

- **Source:** `jesse/indicators/*.py` - one indicator per file.
- **Essence:** pure-function indicators keyed by name; numba `@njit` decorators on hot loops; cache decorator for bar-level memoisation.
- **Destination:** `ml/features/indicators/` — port only what the active strategies need (ATR, ADX, RSI, MACD, EMA, BB, Stochastic, OBV, VWAP ≈ 15 indicators suffices for MVP).
- **Adaptation:** pure-numpy first; numba as optional accelerator behind a feature flag. Every indicator has a Decimal-safe wrapper that rounds inputs to tick grid before calc.
- **Licence:** MIT.

## 4. Backtest + live parity engine

- **Source:** `jesse/modes/backtest_mode.py` + `jesse/modes/live_mode.py`.
- **Essence:** same `Strategy` class ships backtest and live; the modes differ only in the driver (time loop vs. WS loop).
- **Destination:** `app/core/engine.py` is designed for this — `BacktestEngine` + `LiveEngine` share a `_run_candle(candle)` method.
- **Adaptation:** clean-room. Pattern is "one Strategy, two drivers."
- **Licence:** MIT (pattern).

## 5. Position class with partial TP/SL

- **Source:** `jesse/models/Position.py`.
- **Essence:** `take_profit_at` + `stop_loss_at` accept arrays → partial scale-outs; the engine computes average cost and remaining qty.
- **Destination:** `execution/positions.py`.
- **Adaptation:** enforce integer contract accounting; integrate with `risk.PhaseAwareSizer` for each partial.
- **Licence:** MIT.

## 6. Metrics + tearsheet generator

- **Source:** `jesse/services/metrics.py`.
- **Essence:** given a trade log, returns Sharpe, Sortino, Calmar, win rate, PF, expectancy, max DD, CAGR.
- **Destination:** `backtesting/metrics/performance.py`.
- **Adaptation:** add TopStep-specific metrics — TDD-breach count, MLL-breach count, consistency-rule score — alongside the classics.
- **Licence:** MIT.

## 7. Store / candle repository

- **Source:** `jesse/store/*`.
- **Essence:** in-process ring buffer per `(exchange, symbol, timeframe)`; O(1) access to last N bars; persists to disk for restart.
- **Destination:** `data/cache/candle_ring.py`.
- **Adaptation:** use `collections.deque` instead of Jesse's custom store; persist via `data/cache/parquet_cache.py`.
- **Licence:** MIT.

## 8. Multi-timeframe context switching

- **Source:** `Strategy.get_candles()` + higher-TF helpers.
- **Essence:** inside a strategy, ask for the current bar on any registered timeframe; the engine keeps them aligned.
- **Destination:** `app/core/strategy_base.py` → `self.candles(symbol, timeframe, lookback=N)`.
- **Adaptation:** implemented via our existing `data/feeds/timeframe_synthesis.py` (Step 1).
- **Licence:** MIT (pattern).

## 9. Live loop WS reconnect + backfill

- **Source:** `jesse/modes/live_mode.py` + `exchanges/*`.
- **Essence:** on WS disconnect, reconnect with exponential backoff; on reconnect, backfill missed candles from REST before resuming strategy ticks.
- **Destination:** `live/reconciliation.py`.
- **Adaptation:** applied to Tradovate/Rithmic feeds — Step 3 work, scaffolded here only as a design reference.
- **Licence:** MIT.

## 10. Optuna optimize mode

- **Source:** `jesse/modes/optimize_mode.py`.
- **Essence:** Optuna TPE sampler over strategy `hyperparams()` dict; prunes unpromising trials early via median pruner.
- **Destination:** `backtesting/hyperopt/optuna_runner.py`.
- **Adaptation:** same pattern; loss function pluggable (Sharpe-adjusted-TDD is the Step-3 headline).
- **Licence:** MIT.

---

## Adaptation summary

| # | Feature | Dest | Copy style |
|---|---|---|---|
| 1 | Strategy base class | `app/core/strategy_base.py` | clean-room adapt |
| 2 | Routes | `config/strategies/` + `app/core/route_registry.py` | clean-room (YAML) |
| 3 | Indicator library | `ml/features/indicators/` | subset port (MIT) |
| 4 | Backtest/live parity | `app/core/engine.py` | pattern-only |
| 5 | Position class | `execution/positions.py` | clean-room |
| 6 | Metrics | `backtesting/metrics/performance.py` | clean-room |
| 7 | Candle ring buffer | `data/cache/candle_ring.py` | clean-room |
| 8 | Multi-TF context | strategy base + Step-1 synth | pattern |
| 9 | Live reconnect | `live/reconciliation.py` (Step 3) | pattern |
| 10 | Optuna runner | `backtesting/hyperopt/optuna_runner.py` | pattern |

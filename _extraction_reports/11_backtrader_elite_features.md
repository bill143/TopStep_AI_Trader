# 11 — Backtrader Elite Features (top 10)

**Source licence:** GPL-3.0 ❌ **COPY BLOCKED.**

This document describes the **patterns** we admire in backtrader. None of the code below is copied. Our Phase-4 clean-room event engine is inspired only by the public design described here, not by reading backtrader source files.

For any deeper integration, we install backtrader via pip and wrap it behind an adapter in `strategies/backtrader_strats/_adapter.py` at runtime — again, no code copied.

---

## 1. Cerebro event loop

- **Pattern:** a single object orchestrates the timeline, iterating bar-by-bar across N data feeds, routing events to strategies, broker, analyzers, observers in a deterministic order.
- **Destination:** `app/core/engine.py` → `BacktestEngine.run()`. Clean-room event loop.
- **Adaptation:** we keep the pattern but design for futures (integer contracts, TopStep rule integration). No copy.

## 2. Strategy base class

- **Pattern:** `next()` method called per bar; self.buy / self.sell for orders; self.data as current bar.
- **Destination:** `app/core/strategy_base.py`.
- **Adaptation:** our design leans on `on_candle(ctx)` rather than `next()` — a name/shape choice.

## 3. Analyzers (Sharpe, DrawDown, SQN, TradeAnalyzer, Calmar, VWR)

- **Pattern:** pluggable post-hoc metric calculators that subscribe to trade/equity events.
- **Destination:** `backtesting/metrics/` — clean-room reimplementation.

## 4. BrokerBack simulator (commission, slippage, margin)

- **Pattern:** a deterministic back-test broker that models order routing, fills, partial fills, commission, slippage, margin.
- **Destination:** `execution/paper/simulator.py` (Step 3).
- **Adaptation:** our broker sim hard-codes CME futures rules (tick-value, round-trip commission, overnight margin) from `config/symbols/topstep_instruments.yaml`.

## 5. ResamplerFilter (multi-timeframe)

- **Pattern:** lift 1-min bars to 5m/15m/1h on the fly; preserve alignment.
- **Destination:** **already shipped** in Step 1 as `data/feeds/timeframe_synthesis.py`.

## 6. Multi-data feeds

- **Pattern:** attach N data feeds to the engine; strategies can subscribe to any.
- **Destination:** `app/core/engine.py` data registry.

## 7. Sizers

- **Pattern:** position-sizing decoupled from Strategy; plug in `FixedSize`, `PercentSizer`, etc.
- **Destination:** **already shipped** in Step 1 as `risk/position_sizing/phase_aware_sizer.py` + `risk/position_sizing/min_stop_clamp.py`.

## 8. Observers

- **Pattern:** read-only components that watch engine state (equity, positions) and emit metrics without polluting Strategy code.
- **Destination:** `app/core/observers/` — thin pub/sub over the engine's event bus.

## 9. optstrategy parameter sweeps

- **Pattern:** Cartesian sweep of strategy params; returns a grid of results.
- **Destination:** **already shipped** in Step 1 as `backtesting/sweep/max_effort_grid.py`. Hyperopt layer (Optuna) comes next.

## 10. CommInfoBase (commission schemes)

- **Pattern:** pluggable commission calculator; per-contract, percentage, or tiered.
- **Destination:** `execution/paper/commissions.py` (Step 3).
- **Adaptation:** ship with ready-made profiles for CME micros (round-trip $0.25-$4 per contract).

---

## Copy ledger

| Files copied from backtrader | **0** |
| --- | --- |
| Files paraphrased from backtrader | **0** |
| Design-reference-only inspirations | 10 patterns above |

## Runtime-dependency stance

If we ever need deep backtrader integration — **not required for Step 2** — we add `backtrader` to `requirements.txt` and use it from an adapter. The adapter becomes GPL-affected user code (we run it); our own modules remain under our own licence because GPL viral-linking does not apply to pip-installed libraries used through their public API.

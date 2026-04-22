# 09 — FinRL Elite Features (top 10)

**Source licence:** MIT ✅ copy-able with attribution.
**Destination license posture:** TopStep AI Trader project internal.

Every feature below lists source path, the essence (no code copied), and the destination + adaptations for Step 3 integration.

---

## 1. Unified DRL agent wrapper (Stable-Baselines3)

- **Source:** `finrl/agents/stablebaselines3/models.py` — `DRLAgent`, `DRLEnsembleAgent`.
- **Essence:** one constructor abstracts `PPO | A2C | DDPG | SAC | TD3` over a Gym env. Methods: `get_model(name, policy, kwargs)`, `train_model(model, total_timesteps)`, `DRL_prediction(model, env)`.
- **Destination:** `ml/agents/drl_agent.py` + `ml/agents/__init__.py`.
- **Adaptation:** keep SB3 as the backend (most maintained), drop ElegantRL/RLlib branches. Add Decimal-to-float shim at the env boundary.
- **Licence:** MIT → can copy structure; prefer a clean-room rewrite using the same SB3 API surface.

## 2. StockTradingEnv (adapted for futures)

- **Source:** `finrl/meta/env_stock_trading/env_stocktrading.py` — `StockTradingEnv` (gym env).
- **Essence:** observation = [balance, positions, tech_indicators]; action ∈ [-1, 1]^n; reward = Δ portfolio value − cost.
- **Destination:** `ml/envs/futures_trading_env.py`.
- **Adaptation:** swap "shares" for "contracts"; enforce **integer** position sizes (futures aren't fractional); gate every proposed action through `risk.pre_trade_simulator`. Reward is `realised_pnl_dollars - commissions - TDD_proximity_penalty`. TDD-aware reward (see §4) is a step-1 guarantee against DRL agents exploiting phantom rewards.
- **Licence:** MIT → adapt in clean-room style.

## 3. PortfolioOptimizationEnv

- **Source:** `finrl/meta/env_portfolio_optimization/env_portfolio_optimization.py`.
- **Essence:** continuous action space over portfolio weights; action projected to simplex (Dirichlet).
- **Destination:** `ml/envs/portfolio_futures_env.py`.
- **Adaptation:** re-scale weights into integer contract counts via `risk.PhaseAwareSizer` at action-apply time. Keep target-weight semantics for agent training, integer rounding in the env step.
- **Licence:** MIT.

## 4. Reward shaping — differential Sharpe + TDD penalty

- **Source:** `finrl/meta/env_stock_trading/env_stocktrading.py` reward function.
- **Essence:** step reward typically uses Δ portfolio value. Differential Sharpe (A/B incremental) gives constant-time Sharpe-like reward.
- **Destination:** `ml/agents/reward_shapers.py`.
- **Adaptation:** add **TopStep-aware** terms: `−k × (floor_proximity)` where `floor_proximity = 1 - min(1, (equity − TDD_floor) / buffer)`. This trains agents to avoid the TDD cliff. Second term: `−m × consistency_violation` to discourage one-day P&L concentration. Both k, m configurable per phase.
- **Licence:** MIT; the TopStep-specific terms are our clean-room addition.

## 5. FeatureEngineer (technical-indicator pipeline)

- **Source:** `finrl/meta/preprocessor/preprocessors.py` → `FeatureEngineer`.
- **Essence:** given an OHLCV panel, adds RSI, MACD, Bollinger %B, ATR, ADX, and a turbulence index; one API for panel + window preprocessing.
- **Destination:** `ml/features/feature_engineer.py`.
- **Adaptation:** use `ta-lib` where available, pure-numpy fallbacks for portability; vectorised over (symbol × time); Pandas + pyarrow I/O.
- **Licence:** MIT.

## 6. Turbulence index

- **Source:** `FeatureEngineer.add_turbulence` (Kritzman & Li, 2010).
- **Essence:** Mahalanobis-distance of today's return vector from its historical distribution → regime indicator.
- **Destination:** `ml/features/turbulence.py`.
- **Adaptation:** rolling lookback window parameterised per phase; drive a "size-halving" gate in the risk layer (`PhaseAwareSizer` can consume it).
- **Licence:** MIT.

## 7. Ensemble DRL runner

- **Source:** `finrl/agents/stablebaselines3/models.py` → `DRLEnsembleAgent`.
- **Essence:** trains multiple agents (PPO + A2C + SAC), picks the best by rolling Sharpe every N steps, routes action through the current champion.
- **Destination:** `ml/ensemble/drl_ensemble.py`.
- **Adaptation:** add a fused voting mode (weighted average action) in addition to best-of-N, governed by the ensemble meta-controller (Phase 3 fusion architecture, §C).
- **Licence:** MIT.

## 8. Yahoo / CCXT / Alpaca data processors

- **Source:** `finrl/meta/data_processors/processor_*.py`.
- **Essence:** common `download_data / clean_data / add_technical_indicator / add_vix / df_to_array` API.
- **Destination:** for Step 2 we already have our own `data/feeds` + `data/cache` stack - extract only the **panel-to-array** helper that flattens `(time × symbol × feature)` into a tensor for DRL envs.
- **Adaptation:** thin reimplementation at `ml/features/panel_to_array.py`.
- **Licence:** MIT.

## 9. Paper-trading bridge

- **Source:** `finrl/meta/paper_trading/*`.
- **Essence:** same Strategy executes in backtest and paper, backed by Alpaca (equities) or IB (futures).
- **Destination:** we have `execution/paper/` scaffolded in Step 1. Implement as a simulator wrapping the same `IOrderService` protocol used by live adapters; no direct FinRL code reuse needed.
- **Adaptation:** pattern-only.
- **Licence:** MIT but mostly shape-matching.

## 10. pyfolio-reloaded tearsheet integration

- **Source:** `finrl/plot.py` + `pyfolio-reloaded` dep.
- **Essence:** publishes canonical tearsheet (returns, DD, rolling Sharpe, exposure).
- **Destination:** `compliance/daily_report.py` (Step 3).
- **Adaptation:** optional dep; our core metrics live in `backtesting/metrics/` (Step 3). Pattern-only reference.
- **Licence:** MIT.

---

## Adaptation summary

| # | Feature | Dest | Copy style |
|---|---|---|---|
| 1 | DRLAgent | `ml/agents/drl_agent.py` | clean-room wrapper over SB3 |
| 2 | StockTradingEnv | `ml/envs/futures_trading_env.py` | pattern-adapted (futures + risk gate) |
| 3 | PortfolioOptimizationEnv | `ml/envs/portfolio_futures_env.py` | pattern-adapted |
| 4 | Reward shaping | `ml/agents/reward_shapers.py` | clean-room (TDD/consistency terms) |
| 5 | FeatureEngineer | `ml/features/feature_engineer.py` | clean-room |
| 6 | Turbulence index | `ml/features/turbulence.py` | clean-room |
| 7 | Ensemble runner | `ml/ensemble/drl_ensemble.py` | pattern-adapted (fused voting) |
| 8 | Panel-to-array | `ml/features/panel_to_array.py` | clean-room helper |
| 9 | Paper bridge | `execution/paper/simulator.py` | pattern-only |
| 10 | Tearsheet integration | `compliance/daily_report.py` | pattern-only |

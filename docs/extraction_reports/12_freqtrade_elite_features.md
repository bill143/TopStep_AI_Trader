# 12 — Freqtrade Elite Features (top 10)

**Source licence:** GPL-3.0 ❌ **COPY BLOCKED.**

Same posture as backtrader (doc 11) — designs below are **reference-only**; no code copied. Any deep integration is via `pip install freqtrade` behind a thin adapter.

---

## 1. Hyperopt (Optuna TPE over strategy params)

- **Pattern:** Optuna sampler over declared `hyperparam_space`; pluggable loss (Sharpe, Sortino, OnlyProfitHyperOptLoss, etc.); median pruning; CPU/GPU-parallel.
- **Destination:** `backtesting/hyperopt/optuna_runner.py` + `backtesting/hyperopt/loss/*.py` (Step 3 clean-room).
- **TopStep twist:** add `TopStepRiskAdjustedSharpe` loss that penalises TDD-breach trials heavily — a trial that would have breached gets `-inf` so Optuna kills it early.

## 2. FreqAI pipeline

- **Pattern:** one ML model per pair, trained on `data_kitchen` features, auto-retrained every N trades; labels = future return over horizon; predictions fed back into strategy `populate_indicators`.
- **Destination:** `ml/freqai/pipeline.py` (Step 3 clean-room).
- **TopStep twist:** pair ≡ symbol; label = future return clipped to max-risk-per-trade bounds.

## 3. Edge (win-rate + R/R sizing)

- **Pattern:** estimate per-pair win rate + average R/R from a historical window; size positions so expected edge ≥ threshold; drop pairs below threshold.
- **Destination:** `risk/position_sizing/edge_sizer.py` (Step 3 clean-room).
- **TopStep twist:** composed **under** `PhaseAwareSizer` — Edge proposes, Phase caps dispose.

## 4. StoplossGuard (protection)

- **Pattern:** pause trading for N minutes if M stoplosses fire within the last K hours.
- **Destination:** `risk/compliance/protections/stoploss_guard.py` (Step 3 clean-room).

## 5. MaxDrawdownProtection

- **Pattern:** pause trading when rolling drawdown over a lookback window exceeds a threshold.
- **Destination:** `risk/compliance/protections/max_drawdown_protection.py` (Step 3 clean-room).
- **TopStep twist:** the hard rule is already `TrailingDrawdownLedger`; this protection is a **soft pre-emptive pause**.

## 6. CooldownPeriod

- **Pattern:** per-symbol lockout for N minutes after a losing trade.
- **Destination:** `risk/compliance/protections/cooldown_period.py` (Step 3 clean-room).

## 7. Strategy interface v3

- **Pattern:** `populate_indicators`, `populate_entry_trend`, `populate_exit_trend`, `custom_stoploss`, `custom_exit`, `confirm_trade_entry`, `confirm_trade_exit`.
- **Destination:** already aligned with our `StrategyBase` hooks (§1 of `10_jesse_elite_features.md`). We keep Jesse's naming but adopt Freqtrade's `confirm_trade_entry/exit` last-mile veto hooks.

## 8. RPC controller (Telegram / Discord / Webhook / REST)

- **Pattern:** unified `RPC` interface with per-channel adapters; commands `/status`, `/profit`, `/performance`, `/reload_config`, `/start`, `/stop`.
- **Destination:** `app/api/rpc_controller.py` (Step 3 clean-room).
- **TopStep twist:** add `/tdd`, `/mll`, `/consistency`, `/killswitch` commands wired to our Step-1 rule engine snapshots.

## 9. Pairlist manager (composable filters)

- **Pattern:** StaticPairList → VolumePairList → AgeFilter → SpreadFilter → VolatilityFilter, each chainable.
- **Destination:** for futures the "pairlist" becomes a **symbol roster**; composable filters still apply.
- **Location:** `config/strategies/universe.yaml` + `app/core/universe_filter.py` (Step 3).

## 10. Plot generator (plotly equity + trade markers)

- **Pattern:** interactive HTML plots for backtest output; trade markers overlaid on OHLC + indicator panes.
- **Destination:** `backtesting/plot/plotly_tearsheet.py` (Step 3 clean-room).

---

## Copy ledger

| Files copied from freqtrade | **0** |
| --- | --- |
| Files paraphrased from freqtrade | **0** |
| Design-reference-only inspirations | 10 patterns above |

## Adaptation strategy

Every Freqtrade pattern we want to own gets a clean-room Python module under our tree. Optuna, scikit-learn, lightgbm, torch are on `requirements.txt` as needed — their own licences (BSD / Apache) do not transfer.

# 07 — Freqtrade Inventory

**Source:** https://github.com/freqtrade/freqtrade.git
**Clone:** `_source_repos/freqtrade`
**License:** **GPL-3.0** — **COPYLEFT**. **Cannot copy code** into a non-GPL project.
**Analyst:** Claude Opus 4.7 (1M), 2026-04-21.

## License implication

Same as backtrader — GPL-3 poisons copies with copyleft. Freqtrade is **used as a runtime dependency** via `pip install freqtrade` or **reimplemented clean-room** behind adapters. No Freqtrade source lands in our tree. Specific features are reimplemented where the benefit is high enough to justify the work (Edge sizing, Hyperopt wrapper, Protections). Others are left as runtime-dep wrappers.

## Directory tree (top 2 levels)

```
freqtrade/
├── LICENSE                      (GPL-3.0)
├── README.md
├── pyproject.toml
├── requirements*.txt            (base, dev, freqai, freqai-rl, hyperopt, plot)
├── freqtrade/
│   ├── __main__.py
│   ├── main.py
│   ├── freqtradebot.py          (main bot orchestrator)
│   ├── worker.py                (process loop)
│   ├── commands/                (CLI commands)
│   ├── configuration/           (JSON schema + Pydantic-like validation)
│   ├── config_schema/
│   ├── constants.py
│   ├── data/                    (history, dataprovider, btanalysis, ...)
│   ├── enums/
│   ├── exchange/                (ccxt-backed broker adapters)
│   ├── freqai/                  (FreqAI ML pipeline)
│   │   ├── freqai_interface.py
│   │   ├── data_drawer.py
│   │   ├── data_kitchen.py      (feature engineering)
│   │   ├── base_models/         (PyTorch / LightGBM / XGBoost / CatBoost)
│   │   ├── prediction_models/
│   │   ├── RL/                  (FreqAI RL loop)
│   │   ├── tensorboard/
│   │   └── torch/
│   ├── optimize/
│   │   ├── backtesting.py       (backtest engine)
│   │   ├── hyperopt/            (Optuna-powered hyperopt)
│   │   ├── hyperopt_loss/       (Sharpe, Sortino, Calmar, ... as loss functions)
│   │   ├── analysis/
│   │   └── space/               (hyperparam space definitions)
│   ├── persistence/             (Trade + Order ORM)
│   ├── plot/
│   ├── plugins/                 (pairlist + protections)
│   │   ├── pairlist/            (StaticPairList, VolumePairList, ...)
│   │   ├── protections/
│   │   │   ├── cooldown_period.py
│   │   │   ├── low_profit_pairs.py
│   │   │   ├── max_drawdown_protection.py
│   │   │   └── stoploss_guard.py
│   │   ├── pairlistmanager.py
│   │   └── protectionmanager.py
│   ├── rpc/                     (Telegram, Discord, Webhook, REST)
│   ├── strategy/                (Strategy interface v3)
│   ├── templates/               (user strategy templates)
│   ├── resolvers/               (dynamic module loader)
│   ├── vendor/                  (third-party vendored code)
│   └── wallets.py
├── docs/                        (mkdocs)
├── tests/
├── user_data/                   (user strategies, models, data)
└── ft_client/                   (REST client library)
```

## Metrics

| Metric | Value |
|---|---|
| Python files | ~340 |
| Language | Python 3 (>= 3.11) |
| License | **GPL-3.0** (copyleft) |
| Primary focus | Spot + futures crypto, but architecture is asset-neutral |

## Entry points

| Path | Role |
|---|---|
| `freqtrade/__main__.py` | `python -m freqtrade` entry |
| `freqtrade/main.py` | CLI dispatch |
| `freqtrade/freqtradebot.py` | `FreqtradeBot` main orchestrator (live + dry-run) |
| `freqtrade/worker.py` | Process loop (heartbeat, state machine) |
| `freqtrade/optimize/backtesting.py` | `Backtesting.backtest()` |
| `freqtrade/optimize/hyperopt/hyperopt.py` | `Hyperopt.start()` |

## Dependencies (top)

`numpy`, `pandas`, `ccxt` (broker), `SQLAlchemy`, `python-telegram-bot`, `httpx`, `ft-pandas-ta`, `ta-lib`, `technical`, `cryptography`, `cachetools`, `tabulate`, `jsonschema`, `jinja2`, `joblib`, `rich`, `pyarrow`. Hyperopt + FreqAI pull in `optuna`, `scikit-learn`, `torch`, `lightgbm`, `xgboost`, `catboost`, `tensorflow` (optional).

## Elite feature shortlist (top 10)

(documented as **design references**; Step 2 reimplements only high-value pieces clean-room)

1. **Hyperopt** — Optuna-driven Bayesian hyperparameter search over strategy params; pluggable loss functions.
2. **FreqAI interface** — background worker that trains an ML model per pair per retrain interval, persists to disk, loads at trade time.
3. **Edge** (historically top-level module; the edge/ folder is absent in the current layout — Edge logic is now integrated via `StrategyInterface` + `Trade` state) — win-rate + risk/reward based sizing; equivalent reimplemented in `risk/position_sizing/edge_sizer.py`.
4. **Protections stack**:
   - `stoploss_guard.py` - pause trading after N stoplosses in M minutes
   - `max_drawdown_protection.py` - pause trading when rolling DD breaches threshold
   - `cooldown_period.py` - per-symbol lockout after a loss
   - `low_profit_pairs.py` - drop pairs with low aggregate PnL
5. **Strategy interface v3** — `populate_indicators`, `populate_entry_trend`, `populate_exit_trend`, `custom_stoploss`, `custom_entry_price`, `custom_exit_price`, `confirm_trade_entry`, `confirm_trade_exit`.
6. **RPC controllers** — Telegram + Discord + Webhook + REST, all behind a unified `RPC` interface; commands like `/start /stop /status /profit /performance /reload_config`.
7. **Pairlist manager** — composable pairlist filters (volume, age, spread, volatility).
8. **Backtest engine** — event-driven, handles fees / spreads / protections natively; produces a rich result object.
9. **DataProvider** — single abstraction over `historic_ohlcv` + `get_pair_dataframe` that strategies use identically in backtest and live.
10. **Plot generator (plotly)** — interactive backtest visualisations: equity curve, trade markers, indicator overlays.

## Copy decision

**DO NOT COPY.** Use as runtime dependency if ever warranted; default Step-2 stance is **clean-room reimplementation of the subset we need** (Edge sizer, protections stack, Hyperopt Optuna wrapper, RPC pattern). Full detail in `12_freqtrade_elite_features.md`.

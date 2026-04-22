# 04 — FinRL Inventory

**Source:** https://github.com/AI4Finance-Foundation/FinRL.git
**Clone:** `_source_repos/FinRL` (shallow, depth=1)
**License:** **MIT** — permissive, extraction allowed with attribution.
**Analyst:** Claude Opus 4.7 (1M), 2026-04-21.

## Directory tree (top 2 levels)

```
FinRL/
├── LICENSE                      (MIT)
├── README.md
├── pyproject.toml
├── requirements.txt
├── setup.py
├── finrl/
│   ├── agents/
│   │   ├── elegantrl/           (ElegantRL DRL agents)
│   │   ├── portfolio_optimization/
│   │   ├── rllib/               (Ray RLlib agents)
│   │   └── stablebaselines3/    (SB3 PPO, A2C, DDPG, SAC, TD3 wrappers)
│   ├── applications/            (crypto/portfolio/stock demos)
│   ├── meta/                    (environments + data processors)
│   │   ├── data_processor.py
│   │   ├── data_processors/     (Yahoo, CCXT, Alpaca, IB adapters)
│   │   ├── env_cryptocurrency_trading/
│   │   ├── env_portfolio_allocation/
│   │   ├── env_portfolio_optimization/
│   │   ├── env_stock_trading/   (StockTradingEnv - classic)
│   │   ├── paper_trading/
│   │   └── preprocessor/        (feature engineering pipeline)
│   ├── config.py
│   ├── main.py
│   ├── plot.py
│   ├── train.py                 (train.py - main training entrypoint)
│   ├── trade.py                 (trade.py - live execution)
│   └── test.py
├── examples/                    (Jupyter notebooks)
├── docs/
└── unit_tests/
```

## Metrics

| Metric | Value |
|---|---|
| Python files (prod) | ~78 |
| Language | Python 3 (>= 3.9) |
| License | **MIT** (permissive) |
| Primary DRL backends | Stable-Baselines3, ElegantRL, Ray RLlib |
| Env framework | `gymnasium` |

## Entry points

| Path | Role |
|---|---|
| `finrl/main.py` | CLI entrypoint |
| `finrl/train.py` | Training driver (agent × env × data) |
| `finrl/trade.py` | Live/paper execution driver |
| `finrl/meta/env_stock_trading/env_stocktrading.py` | StockTradingEnv (gym) |
| `finrl/agents/stablebaselines3/models.py` | SB3 DRLAgent wrapper |

## Dependencies (top)

`stable-baselines3`, `elegantrl`, `ray[default,tune]`, `gymnasium`, `numpy`, `pandas`, `scikit-learn`, `pyfolio-reloaded`, `matplotlib`, `ccxt`, `alpaca-py`, `pandas_market_calendars`, `jqdatasdk`.

## Elite feature shortlist (top 10)

1. **DRLAgent (SB3 wrapper)** — unified `PPO/A2C/DDPG/SAC/TD3` constructor with `train()` + `predict()` over a Gym env.
2. **StockTradingEnv** — action space `[-1, 1]^n` interpreted as buy/sell/hold per symbol; reward = delta portfolio value.
3. **PortfolioOptimizationEnv** — continuous portfolio-weight action space (Dirichlet-projected).
4. **Ensemble runner** — trains multiple agents and picks best by rolling Sharpe.
5. **FeatureEngineer** — indicator pipeline (RSI, MACD, Bollinger, ATR, ADX, turbulence index).
6. **Turbulence index** — market-stress feature that dampens position sizing on high-vol regimes.
7. **Differential Sharpe reward shaping** — incremental reward approximating Sharpe in constant time.
8. **Data processors** — `YahooDownloader`, `CCXTProcessor`, `AlpacaProcessor` with consistent OHLCV schema.
9. **Ray RLlib wrapper** — distributed training across cluster (GPU pools).
10. **Paper trading bridge** — same strategy class runs backtest + paper (Alpaca / IB).

## Copy decision

**COPY-ABLE with attribution.** Per-feature adaptation notes land in `09_FinRL_elite_features.md`.

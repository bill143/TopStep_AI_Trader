# 05 — Jesse Inventory

**Source:** https://github.com/jesse-ai/jesse.git
**Clone:** `_source_repos/jesse`
**License:** **MIT** — permissive, extraction allowed with attribution.
**Analyst:** Claude Opus 4.7 (1M), 2026-04-21.

## Directory tree (top 2 levels)

```
jesse/
├── LICENSE                      (MIT)
├── README.md
├── pyproject.toml
├── requirements.txt
├── setup.py
├── Dockerfile
├── jesse/
│   ├── __init__.py
│   ├── cli.py                   (click-based CLI)
│   ├── config.py
│   ├── constants.py
│   ├── candle_pipelines/
│   ├── controllers/             (web UI controllers)
│   ├── enums/
│   ├── exceptions/
│   ├── exchanges/               (broker adapters - bitfinex, binance, etc.)
│   ├── factories/               (data factories)
│   ├── helpers.py
│   ├── indicators/              (150+ indicator modules, one per file)
│   ├── libs/
│   ├── models/                  (Peewee ORM models)
│   ├── modes/                   (backtest_mode, import_candles_mode, live_mode)
│   ├── repositories/            (data repositories)
│   ├── research/                (research-mode helpers)
│   ├── routes/                  (strategy routing config)
│   ├── services/                (metrics, db, cache, logger)
│   ├── static/
│   ├── store/                   (state store)
│   ├── strategies/              (Strategy base class + examples)
│   └── testing_utils.py
├── tests/
└── utils/
```

## Metrics

| Metric | Value |
|---|---|
| Python files | ~507 |
| Language | Python 3 (>= 3.10) |
| License | **MIT** (permissive) |
| Indicators | 150+ (one per file in `jesse/indicators/`) |
| Framework style | Class-based Strategy with event hooks |

## Entry points

| Path | Role |
|---|---|
| `jesse/cli.py` | Click CLI (`jesse backtest`, `jesse live`, `jesse import-candles`, etc.) |
| `jesse/strategies/Strategy.py` | Base `Strategy` class - override in user land |
| `jesse/modes/backtest_mode.py` | Backtest driver |
| `jesse/modes/live_mode.py` | Live driver (parity with backtest) |
| `jesse/routes/__init__.py` | Strategy routing config |

## Dependencies (top)

`arrow`, `numpy`, `pandas`, `peewee` + `psycopg2-binary` (Postgres), `fastapi`, `uvicorn`, `websockets`, `redis` + `aioredis`, `numba`, `optuna`, `scipy`, `statsmodels`, `PyJWT`, `cryptography`.

## Elite feature shortlist (top 10)

1. **Strategy base class** — `on_open_position`, `on_stop_loss`, `on_take_profit`, `should_long`, `should_short`, `go_long`, `go_short`, `update_position` event hooks.
2. **Routes + data_routes** — declarative `(exchange, symbol, timeframe, Strategy)` mapping; strategies can subscribe to multiple symbol/TF streams.
3. **150+ indicator library** — one indicator per file, `adx.py`, `rsi.py`, `bollinger_bands.py`, etc. Numba-accelerated.
4. **Backtest + live parity engine** — same `Strategy` class runs in both modes; ensures deterministic behaviour switch.
5. **Candle store** — ring buffer per (exchange, symbol, timeframe).
6. **Liquidation / funding handling** — crypto-specific; still useful pattern for futures margin accounting.
7. **Position class with partial TP/SL** — `take_profit_at`, `stop_loss_at` ranges.
8. **Metrics + tearsheet generator** — `services/metrics.py` emits Sharpe, Sortino, Calmar, win rate, PF, max DD, expectancy.
9. **Research mode** — `research.backtest()` for notebook-style experiments.
10. **Optuna-powered optimize mode** — Bayesian hyper-param sweeps wired through optuna.

## Copy decision

**COPY-ABLE with attribution.** Jesse is MIT — but structurally heavy (Postgres + Redis + FastAPI). For Step 2 we extract **patterns**, not the full app shell, to keep TopStep AI Trader's deps lean. Specific feature adaptations land in `10_jesse_elite_features.md`.

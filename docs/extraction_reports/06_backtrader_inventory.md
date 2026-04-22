# 06 — Backtrader Inventory

**Source:** https://github.com/backtrader/backtrader.git
**Clone:** `_source_repos/backtrader`
**License:** **GPL-3.0** — **COPYLEFT**. **Cannot copy code** into a non-GPL project.
**Analyst:** Claude Opus 4.7 (1M), 2026-04-21.

## License implication

GPL-3 requires any derivative work to also be GPL-3. If we copy backtrader source into this tree, our whole project inherits GPL-3.

**Decision:** backtrader used **as a runtime dependency only** (`pip install backtrader`) behind an adapter that we own and write clean-room. Any code we write in this project stays under our own licence. The adapter sits at `strategies/backtrader_strats/_adapter.py` (yet to build) and imports backtrader at runtime; no backtrader source is ever copied into our tree.

**Alternate path:** reimplement a minimal Cerebro-style event loop clean-room, inspired only by the **design** described in backtrader's public docs. This is what Step 2 Phase 4 actually does - see `14_MASTER_FUSION_ARCHITECTURE.md`.

## Directory tree (top 2 levels)

```
backtrader/
├── LICENSE                      (GPL-3.0)
├── README.rst
├── backtrader/
│   ├── __init__.py
│   ├── cerebro.py               (Cerebro event engine)
│   ├── strategy.py              (Strategy base class)
│   ├── broker.py                (BrokerBack back-test broker)
│   ├── brokers/                 (IB, OANDA, VisualChart)
│   ├── analyzers/               (14 analyzers: Sharpe, DrawDown, SQN, TradeAnalyzer, Calmar, VWR, ...)
│   ├── commissions/
│   ├── feeds/                   (Yahoo, CSV, pandas, generic)
│   ├── filters/
│   ├── indicators/              (built-in TA)
│   ├── observers/               (Broker, Trades, DrawDown, etc.)
│   ├── sizers/                  (FixedSize, PercentSizer, AllInSizer)
│   ├── stores/                  (IB, OANDA)
│   ├── signals/
│   ├── studies/
│   ├── plot/                    (matplotlib plotting)
│   ├── btrun/                   (backtrader-run CLI)
│   ├── analyzer.py
│   ├── comminfo.py
│   ├── dataseries.py
│   ├── feed.py
│   ├── order.py
│   ├── position.py
│   ├── trade.py
│   ├── tradingcal.py
│   ├── resamplerfilter.py       (multi-timeframe resampling)
│   └── ...
├── datas/                       (sample data)
├── samples/                     (example strategies)
├── tests/
├── contrib/
├── tools/
└── changelog.txt
```

## Metrics

| Metric | Value |
|---|---|
| Python files | ~262 |
| Language | Python 2/3 (original) - currently maintained on 3 |
| License | **GPL-3.0** (copyleft) |
| Last active maintenance | Lower than Jesse/Freqtrade |

## Entry points

| Path | Role |
|---|---|
| `backtrader/cerebro.py` | `Cerebro.run()` - event loop over all feeds + strategies |
| `backtrader/strategy.py` | `Strategy` base class |
| `backtrader/broker.py` | `BrokerBack` simulator |
| `backtrader/btrun/btrun.py` | `backtrader-run` CLI |

## Dependencies (top)

**Virtually none** - `backtrader` itself depends only on Python stdlib + matplotlib (optional) + the broker API clients you opt into. Very clean dep surface.

## Elite feature shortlist (top 10)

(documented as **design references only** given the GPL constraint)

1. **Cerebro engine** - deterministic event loop over many feeds, strategies, analyzers.
2. **Sharpe / Sortino / Calmar / SQN / VWR analyzers** - pluggable metrics.
3. **TradeAnalyzer** - per-trade breakdown: PnL, length, hit rate, expectancy.
4. **DrawDown analyzer** - rolling + max drawdown with moneyaveraged variants.
5. **Commission + slippage** - `CommInfoBase` subclasses with per-contract or percentage schemes.
6. **Resamplerfilter** - compress 1m bars to 5m/15m/1h on the fly.
7. **Multi-data feeds** - attach N data feeds, correlate across them.
8. **Sizers** - pluggable position-size components decoupled from Strategy.
9. **Observers** - realtime state observers that don't pollute Strategy code.
10. **`optstrategy`** - sweeps strategy parameter grids (deterministic).

## Copy decision

**DO NOT COPY.** Use as `pip install backtrader` runtime dependency if direct integration is ever warranted; default stance for Step 2 is **clean-room event engine** (see Phase 4 implementation). Elite-feature report `11_backtrader_elite_features.md` documents design-only reference.

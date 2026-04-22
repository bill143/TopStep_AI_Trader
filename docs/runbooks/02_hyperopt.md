# 02 — Hyperparameter optimisation

**Status:** scaffolded via `backtesting/sweep/max_effort_grid.py` (Step 1).
Optuna-based Hyperopt runner ships in **Step 3** at
`backtesting/hyperopt/optuna_runner.py`.

## What ships in Step 2

`MaxEffortGrid` — Cartesian product over up to 1,728 param combinations
(`persona × timeframe × session × indicator_set × risk_multiplier`), executed
in parallel via `ThreadPoolExecutor`.

## How to use the grid today

```python
from decimal import Decimal
from backtesting.sweep.max_effort_grid import GridSpec, MaxEffortGrid


def my_runner(spec) -> dict:
    # Plug in a backtest call here; return {"pnl": Decimal("..."), ...}
    ...


spec = GridSpec(
    personas=("lewis", "damian", "joe"),
    timeframes_minutes=(1, 5, 15, 60),
    sessions=("rth", "eth"),
    indicator_sets=("macd", "rsi"),
    risk_multipliers=(Decimal("0.5"), Decimal("1.0")),
)
results = MaxEffortGrid(runner=my_runner, workers=4).run(spec)
ranked = sorted(results, key=lambda r: r.metrics.get("pnl", Decimal("0")), reverse=True)
```

## What Step 3 adds

- Optuna TPE sampler (Bayesian) instead of exhaustive Cartesian.
- Median pruner for early termination on losers.
- Pluggable loss functions: Sharpe, Sortino, Calmar, and the headline
  **TopStepRiskAdjustedSharpe** which penalises any trial that would have
  breached TDD.
- Parallel across cores + optional distributed via Ray.

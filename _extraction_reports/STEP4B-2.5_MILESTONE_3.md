# Milestone 3 — KronosPrediction Contract

## What was built
Pydantic v2 models at `app/contracts/ml.py`:
- `KronosForecastRequest` — inbound request with symbol, timeframe, horizons[]
- `KronosPrediction` — single-horizon output with horizon, probability_up, confidence, predicted_range, direction
- `KronosMetricsResponse` — rolling accuracy metrics by symbol/timeframe/horizon

Registered in `app/contracts/__init__.py`.

## Files changed
- `app/contracts/ml.py` (new)
- `app/contracts/__init__.py` (updated exports)

## Test delta
- New tests: 6 (TestKronosPrediction x3, TestKronosForecastRequest x3)
- Running total: 746+

## Bugs found
None.

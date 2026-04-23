# Milestone 7 — API Endpoints

## What was built
- `POST /api/ml/kronos/forecast` — accepts {symbol, timeframe, horizons[]}, returns KronosPrediction[] via ForecastResponse
- `GET /api/ml/kronos/metrics` — returns rolling accuracy by symbol/timeframe/horizon

Both require auth (reuses `require_user` dependency). Router registered in main.py.

## Files changed
- `app/services/api_gateway/routers/ml_router.py` (new)
- `app/services/api_gateway/main.py` (added ml_router import + include_router)

## Test delta
- New tests: 7 (request validation x5, router import x2)
- Running total: 773+

## Bugs found
None.

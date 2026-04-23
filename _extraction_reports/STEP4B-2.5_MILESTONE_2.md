# Milestone 2 — KronosFeatureEngineer

## What was built
OHLCV bar data → Kronos-compatible input tensors. Handles conversion from bar dicts/DataFrames to the format expected by KronosPredictor.predict(). Validates minimum bar count (30), fills missing volume, generates future timestamps, and computes pred_len from timeframe/horizon.

## Files changed
- `app/services/ml/kronos/features.py` (new)

## Test delta
- New tests: 7 (TestParseTimeframeMinutes x3, TestKronosFeatureEngineer x4 including shape, edge cases, DataFrame input, missing volume)
- Running total: 740+

## Bugs found
None.

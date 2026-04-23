# Milestone 6 — KronosEvaluator

## What was built
Post-hoc accuracy tracking with two-phase workflow:
1. `record_prediction()` — stores prediction for later evaluation
2. `evaluate()` — compares predicted vs actual direction when real bars arrive

Includes Alembic migration 0003_kronos_predictions (down_revision: 0002_broker_binding) and SQLAlchemy model `KronosPredictionRecord`. Supports both DB-backed and in-memory operation.

## Files changed
- `app/services/ml/kronos/evaluator.py` (new)
- `app/persistence/models/kronos_prediction.py` (new)
- `app/persistence/models/__init__.py` (updated)
- `app/migrations/versions/20260422_1800_0003_kronos_predictions.py` (new)

## Test delta
- New tests: 7 (record/evaluate correct, incorrect, flat, unknown ID, metrics empty, after evaluations, filtered)
- Running total: 766+

## Bugs found
None.

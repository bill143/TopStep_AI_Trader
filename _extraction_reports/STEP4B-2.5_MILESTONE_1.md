# Milestone 1 — KronosClient

## What was built
HTTP client wrapper for local Kronos model inference with retry (tenacity, 3 attempts with exponential backoff), timeout (asyncio.wait_for, 30s default), and circuit breaker (trips after 5 consecutive failures, 60s recovery).

## Files changed
- `app/services/ml/kronos/client.py` (new)
- `app/services/ml/kronos/__init__.py` (new)

## Test delta
- Baseline: 718
- New tests: 15 (TestCircuitBreaker x6, TestHorizonToBars x2, TestKronosClient x7)
- Total: 733+

## Bugs found
None.

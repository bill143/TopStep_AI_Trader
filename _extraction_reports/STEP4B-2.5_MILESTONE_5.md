# Milestone 5 — KronosCache

## What was built
Redis-backed TTL cache keyed on (symbol, timeframe, bar_close_timestamp). TTL from env var KRONOS_CACHE_TTL_SECONDS (default 60). Degrades gracefully when Redis is unavailable — all operations silently no-op.

## Files changed
- `app/services/ml/kronos/cache.py` (new)

## Test delta
- New tests: 9 (TestCacheKey x1, TestKronosCacheNoRedis x3, TestKronosCacheWithMockRedis x5)
- Running total: 759+

## Bugs found
None.

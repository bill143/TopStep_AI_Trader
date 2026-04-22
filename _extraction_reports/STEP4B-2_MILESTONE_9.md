# Step 4B-2 Milestone 9: JWT Expiry Fix

**Status:** COMPLETE  
**Date:** 2026-04-22  
**Tests:** 7 new (718 total passing, 0 regressions)

## Bug

`.env` had `JWT_ACCESS_EXPIRY_MINUTES=30` but the code read `ACCESS_TOKEN_TTL_SECONDS` (default 900 = 15 min). The env var `JWT_ACCESS_EXPIRY_MINUTES` was never read — operator thought they set 30-minute tokens but got 15-minute tokens.

## Fix

`AuthSettings.from_env()` in `app/settings/base.py` now reads both env vars:

1. `ACCESS_TOKEN_TTL_SECONDS` (takes priority, backward-compatible)
2. `JWT_ACCESS_EXPIRY_MINUTES` (fallback, converted to seconds: `minutes * 60`)
3. Default: 900 seconds (15 min) if neither is set

Same pattern for refresh tokens:
1. `REFRESH_TOKEN_TTL_SECONDS` (takes priority)
2. `JWT_REFRESH_EXPIRY_DAYS` (fallback, converted: `days * 86400`)
3. Default: 604800 seconds (7 days)

## Regression tests (7)

1. Default = 900s
2. `ACCESS_TOKEN_TTL_SECONDS=1800` → 1800
3. `JWT_ACCESS_EXPIRY_MINUTES=30` → 1800
4. Both set → seconds wins
5. `JWT_REFRESH_EXPIRY_DAYS=7` → 604800
6. Both refresh vars → seconds wins
7. End-to-end: `mint_pair().expires_in_seconds` matches the configured TTL

## Files Changed

- `app/settings/base.py` — `AuthSettings.from_env()` updated
- `tests/unit/test_jwt_expiry_alignment.py` — new (7 tests)

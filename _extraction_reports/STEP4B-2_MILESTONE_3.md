# Step 4B-2 Milestone 3: UI Pages — /strategies, /backtest, /settings

**Status:** COMPLETE  
**Date:** 2026-04-22  
**Tests:** 17 new (682 total passing, 0 regressions)  
**TypeScript:** Clean (0 errors)

## What Shipped

### Backend — 2 new API routers

| Router | Path | Endpoints |
|--------|------|-----------|
| `strategies_router.py` | `/api/strategies/` | GET list, POST create, GET by id, PATCH update, DELETE |
| `settings_router.py` | `/api/settings/` | GET (with defaults), PUT (with AES-256-GCM encryption for broker creds) |

Both routers mounted in `main.py`. Strategy CRUD uses in-memory store (DB migration deferred to 4B-3). Settings encrypts sensitive broker credential fields via `MASTER_ENCRYPTION_KEY` and returns masked values on read.

### Frontend — 3 production pages

| Page | Key features |
|------|-------------|
| `/strategies` | CRUD table, create/edit form with all strategy fields (symbol, timeframe, direction bias, contracts, stop/TP ticks, tags, enabled toggle). TanStack Query for data. |
| `/backtest` | Configuration panel (strategy selector, date range, equity, commission), results table with metrics (trades, win%, P&L, drawdown, Sharpe, profit factor), detail cards. Backtest engine API wiring deferred to 4B-3. |
| `/settings` | 3 sections: General (theme, symbol, contracts, timezone), Notifications (email/Telegram/Discord/push toggles with credential fields), Broker Credentials (Tradovate 6 fields, Rithmic 3 fields, NinjaTrader path). Save button with confirmation. |

### Tests (17 new)

- **Strategies (10):** list empty, create, list after create, get by ID, update (partial), delete, 404, 401, validation (missing name, zero stop ticks).
- **Settings (7):** get defaults, 401, update theme, update symbol, credential masking, notification toggle, persistence.

## Files Changed

- `app/services/api_gateway/routers/strategies_router.py` (new)
- `app/services/api_gateway/routers/settings_router.py` (new)
- `app/services/api_gateway/main.py` (modified — mount 2 new routers)
- `app/ui/src/app/(dashboard)/strategies/page.tsx` (replaced scaffold)
- `app/ui/src/app/(dashboard)/backtest/page.tsx` (replaced scaffold)
- `app/ui/src/app/(dashboard)/settings/page.tsx` (replaced scaffold)
- `tests/unit/test_strategies_router.py` (new — 10 tests)
- `tests/unit/test_settings_router.py` (new — 7 tests)

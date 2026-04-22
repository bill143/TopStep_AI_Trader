# Step 4B-2 Milestone 1: WebSocket Infrastructure

**Status:** COMPLETE  
**Date:** 2026-04-22  
**Tests:** 31 new (644 total passing, 0 regressions)  
**TypeScript:** Clean (0 errors)

## What Shipped

### Backend — Redis pub/sub WebSocket hub

| File | Purpose |
|------|---------|
| `app/services/api_gateway/ws/__init__.py` | Package exports |
| `app/services/api_gateway/ws/hub.py` | `ConnectionHub` (per-channel client tracking, Redis pub/sub fan-out, ping/pong keepalive, stale reaping) + `RedisPublisher` (fire-and-forget publish from any service) |
| `app/services/api_gateway/ws/auth.py` | JWT auth via query string (`?token=`) or first-message (`{"type":"auth","token":"..."}`) handshake. Custom close codes: 4001 (auth failed), 4002 (auth timeout), 4003 (role denied) |
| `app/services/api_gateway/ws/channels.py` | 5 WebSocket endpoints mounted on the FastAPI app |

### 5 Channels

| Channel | Path | Roles | Redis channel |
|---------|------|-------|---------------|
| Market | `/ws/market/{symbol}` | admin, trader, viewer | `topstep:ws:market:{SYMBOL}` |
| Orders | `/ws/orders` | admin, trader | `topstep:ws:orders` |
| Positions | `/ws/positions` | admin, trader, viewer | `topstep:ws:positions` |
| Risk | `/ws/risk` | admin, trader, viewer | `topstep:ws:risk` |
| Agents | `/ws/agents` | admin, trader | `topstep:ws:agents` |

### Lifespan integration

`app/services/api_gateway/main.py` updated:
- Hub starts with Redis client on startup, stops on shutdown
- Redis graceful degradation: if Redis unavailable, hub runs without fan-out (log warning)
- `app.state.ws_hub` and `app.state.redis` available to downstream code
- WS router mounted (no prefix — paths include `/ws/`)

### Frontend — auto-reconnect hook

| File | Purpose |
|------|---------|
| `app/ui/src/hooks/use-websocket.ts` | `useWebSocket(path)` React hook: JWT from Zustand auth store, exponential backoff (1s→30s cap), ping/pong response, typed messages, clean unmount |

### Tests (31 new)

**Hub tests (11):** accept, disconnect, multi-client, broadcast, stale reaping, Redis subscribe/unsubscribe lifecycle, stop cleanup, client counting.

**Auth tests (20):** query-string happy path (3 roles), first-message happy path (2), expired token (1), missing token — timeout/empty/garbage (3), wrong role — 3 scenarios (3), malformed first message — non-JSON/wrong type/missing field (3), channel-specific role gating — viewer allowed/denied per channel (5).

## Open Questions

None — all channels operational, ready for producers to publish via `RedisPublisher`.

## Files Changed

- `app/services/api_gateway/ws/__init__.py` (new)
- `app/services/api_gateway/ws/hub.py` (new)
- `app/services/api_gateway/ws/auth.py` (new)
- `app/services/api_gateway/ws/channels.py` (new)
- `app/services/api_gateway/main.py` (modified — lifespan + router mount)
- `app/ui/src/hooks/use-websocket.ts` (new)
- `tests/unit/test_ws_hub.py` (new — 11 tests)
- `tests/unit/test_ws_auth.py` (new — 20 tests)

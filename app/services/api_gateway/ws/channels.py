# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 4B-2 - WebSocket channel endpoints
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Five real-time WebSocket channels:

1. ``/ws/market/{symbol}`` — market data streaming (candles, quotes)
2. ``/ws/orders``          — order lifecycle events (submitted, filled, cancelled, rejected)
3. ``/ws/positions``       — position changes (opened, closed, updated)
4. ``/ws/risk``            — risk metric updates (equity, drawdown, alerts, kill-switch)
5. ``/ws/agents``          — agent graph run events (node start/complete/blocked, decisions)

All channels require JWT authentication (query string or first message).
The hub handles Redis fan-out; these endpoints just wire auth → hub.accept → hub.listen.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket

from app.services.api_gateway.ws.auth import authenticate_ws
from app.services.api_gateway.ws.hub import ConnectionHub
from app.services.auth import JwtService

log = logging.getLogger(__name__)

ws_router = APIRouter()

# Singleton hub — initialized by lifespan, shared across endpoints.
# Assigned from main.py lifespan via `channels.hub = ...`.
hub: ConnectionHub | None = None


def _get_hub() -> ConnectionHub:
    if hub is None:
        raise RuntimeError("WebSocket hub not initialized — check lifespan startup")
    return hub


def _build_jwt_service(ws: WebSocket) -> JwtService:
    """Build JwtService from app settings (same as auth_dep.py)."""
    settings = ws.app.state.settings
    return JwtService(
        secret=settings.auth.jwt_secret.get_secret_value(),
        algorithm=settings.auth.jwt_algorithm,
        access_ttl_seconds=settings.auth.access_token_ttl_seconds,
        refresh_ttl_seconds=settings.auth.refresh_token_ttl_seconds,
    )


# ── Channel 1: Market Data ──────────────────────────────────────────────

@ws_router.websocket("/ws/market/{symbol}")
async def ws_market(ws: WebSocket, symbol: str) -> None:
    """Stream market data (candles, quotes, ticks) for a symbol.

    Channel name: ``market:{SYMBOL}`` (e.g., ``market:ES``, ``market:NQ``).
    Producers publish OHLCV candles and quote ticks via RedisPublisher.
    """
    jwt_svc = _build_jwt_service(ws)
    auth = await authenticate_ws(ws, jwt_svc, required_roles=("admin", "trader", "viewer"))
    if not auth:
        return

    h = _get_hub()
    # Per-symbol channel allows targeted subscriptions
    channel = f"market:{symbol.upper()}"
    client = await h.accept(ws, channel=channel, user_id=auth.user_id, role=auth.role)
    await h.listen(client)


# ── Channel 2: Orders ───────────────────────────────────────────────────

@ws_router.websocket("/ws/orders")
async def ws_orders(ws: WebSocket) -> None:
    """Stream order lifecycle events: submitted, filled, cancelled, rejected.

    Channel name: ``orders``.
    All authenticated users receive order events for their account.
    """
    jwt_svc = _build_jwt_service(ws)
    auth = await authenticate_ws(ws, jwt_svc, required_roles=("admin", "trader"))
    if not auth:
        return

    h = _get_hub()
    client = await h.accept(ws, channel="orders", user_id=auth.user_id, role=auth.role)
    await h.listen(client)


# ── Channel 3: Positions ────────────────────────────────────────────────

@ws_router.websocket("/ws/positions")
async def ws_positions(ws: WebSocket) -> None:
    """Stream position changes: opened, closed, qty updated, P&L updates.

    Channel name: ``positions``.
    """
    jwt_svc = _build_jwt_service(ws)
    auth = await authenticate_ws(ws, jwt_svc, required_roles=("admin", "trader", "viewer"))
    if not auth:
        return

    h = _get_hub()
    client = await h.accept(ws, channel="positions", user_id=auth.user_id, role=auth.role)
    await h.listen(client)


# ── Channel 4: Risk ─────────────────────────────────────────────────────

@ws_router.websocket("/ws/risk")
async def ws_risk(ws: WebSocket) -> None:
    """Stream risk metric updates: equity curve, drawdown, alerts, kill-switch.

    Channel name: ``risk``.
    """
    jwt_svc = _build_jwt_service(ws)
    auth = await authenticate_ws(ws, jwt_svc, required_roles=("admin", "trader", "viewer"))
    if not auth:
        return

    h = _get_hub()
    client = await h.accept(ws, channel="risk", user_id=auth.user_id, role=auth.role)
    await h.listen(client)


# ── Channel 5: Agents ───────────────────────────────────────────────────

@ws_router.websocket("/ws/agents")
async def ws_agents(ws: WebSocket) -> None:
    """Stream agent graph events: node start/complete/blocked, decisions, memory writes.

    Channel name: ``agents``.
    """
    jwt_svc = _build_jwt_service(ws)
    auth = await authenticate_ws(ws, jwt_svc, required_roles=("admin", "trader"))
    if not auth:
        return

    h = _get_hub()
    client = await h.accept(ws, channel="agents", user_id=auth.user_id, role=auth.role)
    await h.listen(client)

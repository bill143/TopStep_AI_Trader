# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 4B-2 - WebSocket JWT authentication
# Author: TopStep AI Trader project - Date: 2026-04-22

"""WebSocket authentication: JWT via query string or first-message handshake.

Browsers cannot set custom headers on the WebSocket upgrade request, so we
support two auth patterns:

1. **Query string**: ``ws://host/ws/orders?token=<JWT>``
   - Evaluated immediately on connection.
2. **First message**: client connects without token, then sends
   ``{"type": "auth", "token": "<JWT>"}`` as the first message.
   - Server waits up to AUTH_TIMEOUT_SECONDS for the auth message.

Both paths validate the JWT using the same JwtService used by HTTP endpoints.
On failure, the server sends ``{"type": "auth_error", "detail": "..."}`` and
closes with code 4001 (auth failed) or 4002 (auth timeout).
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket

from app.services.auth import JwtService, TokenValidationError

log = logging.getLogger(__name__)

AUTH_TIMEOUT_SECONDS = 10

# WebSocket close codes for auth failures
WS_CLOSE_AUTH_FAILED = 4001
WS_CLOSE_AUTH_TIMEOUT = 4002
WS_CLOSE_AUTH_ROLE = 4003


@dataclass(frozen=True)
class WsAuthResult:
    """Successful WS authentication result."""
    user_id: str
    role: str
    jti: str


async def authenticate_ws(
    ws: WebSocket,
    jwt_service: JwtService,
    *,
    required_roles: tuple[str, ...] | None = None,
) -> WsAuthResult | None:
    """Authenticate a WebSocket connection.

    Returns WsAuthResult on success, None on failure (connection is closed with
    an appropriate error code).

    Args:
        ws: The WebSocket connection (not yet accepted).
        jwt_service: JWT service for token validation.
        required_roles: If set, the user's role must be in this tuple.
    """
    token: str | None = None

    # Strategy 1: query string
    token = ws.query_params.get("token")

    if token:
        return await _validate_and_authorize(
            ws, jwt_service, token, required_roles=required_roles,
        )

    # Strategy 2: accept first, then wait for auth message
    await ws.accept()
    try:
        raw = await asyncio.wait_for(
            ws.receive_text(), timeout=AUTH_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        await _close_with_error(ws, WS_CLOSE_AUTH_TIMEOUT, "auth timeout")
        return None
    except Exception:
        return None

    try:
        msg = json.loads(raw)
        if msg.get("type") != "auth" or not msg.get("token"):
            await _close_with_error(ws, WS_CLOSE_AUTH_FAILED, "expected auth message")
            return None
        token = msg["token"]
    except (json.JSONDecodeError, KeyError):
        await _close_with_error(ws, WS_CLOSE_AUTH_FAILED, "malformed auth message")
        return None

    return await _validate_and_authorize(
        ws, jwt_service, token, required_roles=required_roles,
        already_accepted=True,
    )


async def _validate_and_authorize(
    ws: WebSocket,
    jwt_service: JwtService,
    token: str,
    *,
    required_roles: tuple[str, ...] | None = None,
    already_accepted: bool = False,
) -> WsAuthResult | None:
    """Validate JWT and check role authorization."""
    try:
        claims = jwt_service.decode(token, expected_type="access")
    except TokenValidationError as exc:
        if not already_accepted:
            await ws.accept()
        await _close_with_error(ws, WS_CLOSE_AUTH_FAILED, str(exc))
        return None

    if required_roles and claims.role not in required_roles:
        if not already_accepted:
            await ws.accept()
        await _close_with_error(
            ws, WS_CLOSE_AUTH_ROLE,
            f"role {claims.role!r} not in {required_roles}",
        )
        return None

    return WsAuthResult(user_id=claims.sub, role=claims.role, jti=claims.jti)


async def _close_with_error(ws: WebSocket, code: int, detail: str) -> None:
    """Send error message and close the WebSocket."""
    try:
        await ws.send_text(json.dumps({"type": "auth_error", "detail": detail}))
        await ws.close(code=code)
    except Exception:
        pass
    log.warning("ws_auth_failed code=%d detail=%s", code, detail)

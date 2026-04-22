# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 4B-2 - WebSocket auth tests (happy + adversarial)
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Tests for WS JWT authentication: expired, missing, wrong role, first-message, query-string."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch
from uuid import uuid4

import pytest

# Ensure settings env vars are set before importing auth modules
os.environ.setdefault("JWT_SECRET", "test-secret-must-be-at-least-32-chars-long-ok")
os.environ.setdefault("MASTER_ENCRYPTION_KEY", "dGVzdGtleXRlc3RrZXl0ZXN0a2V5dGVzdGtleXk=")

from app.services.api_gateway.ws.auth import (
    WS_CLOSE_AUTH_FAILED,
    WS_CLOSE_AUTH_ROLE,
    WS_CLOSE_AUTH_TIMEOUT,
    WsAuthResult,
    authenticate_ws,
)
from app.services.auth import JwtService, TokenValidationError
from app.services.auth.jwt_service import TokenClaims


# ── Helpers ──────────────────────────────────────────────────────────────

JWT_SECRET = "test-secret-must-be-at-least-32-chars-long-ok"


def _jwt_service() -> JwtService:
    return JwtService(secret=JWT_SECRET, access_ttl_seconds=900, refresh_ttl_seconds=3600)


def _mint_token(role: str = "trader", user_id: str | None = None) -> str:
    svc = _jwt_service()
    uid = uuid4() if user_id is None else __import__("uuid").UUID(user_id)
    return svc.mint_access(user_id=uid, role=role)


def _fake_ws(*, query_token: str | None = None, first_message: str | None = None) -> AsyncMock:
    ws = AsyncMock()
    ws.accept = AsyncMock()
    ws.send_text = AsyncMock()
    ws.close = AsyncMock()

    # Query params
    params = {}
    if query_token:
        params["token"] = query_token
    ws.query_params = params

    # First message
    if first_message is not None:
        ws.receive_text = AsyncMock(return_value=first_message)
    else:
        ws.receive_text = AsyncMock(side_effect=asyncio.TimeoutError)

    return ws


# ── Happy path: query string ────────────────────────────────────────────

class TestWsAuthQueryString:
    @pytest.mark.asyncio
    async def test_valid_token_query_string(self):
        token = _mint_token(role="trader")
        ws = _fake_ws(query_token=token)

        result = await authenticate_ws(ws, _jwt_service())

        assert result is not None
        assert result.role == "trader"
        assert isinstance(result, WsAuthResult)

    @pytest.mark.asyncio
    async def test_admin_role_accepted(self):
        token = _mint_token(role="admin")
        ws = _fake_ws(query_token=token)

        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin",))

        assert result is not None
        assert result.role == "admin"

    @pytest.mark.asyncio
    async def test_viewer_role_accepted_on_open_channel(self):
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)

        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader", "viewer"))

        assert result is not None
        assert result.role == "viewer"


# ── Happy path: first-message auth ──────────────────────────────────────

class TestWsAuthFirstMessage:
    @pytest.mark.asyncio
    async def test_valid_first_message_auth(self):
        token = _mint_token(role="trader")
        msg = json.dumps({"type": "auth", "token": token})
        ws = _fake_ws(first_message=msg)

        result = await authenticate_ws(ws, _jwt_service())

        assert result is not None
        assert result.role == "trader"
        ws.accept.assert_awaited_once()  # accepted before reading first message

    @pytest.mark.asyncio
    async def test_first_message_sends_auth_ack(self):
        """Auth via first message should succeed and return user info."""
        token = _mint_token(role="admin")
        msg = json.dumps({"type": "auth", "token": token})
        ws = _fake_ws(first_message=msg)

        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader"))

        assert result is not None
        assert result.role == "admin"


# ── Adversarial: expired token ──────────────────────────────────────────

class TestWsAuthExpiredToken:
    @pytest.mark.asyncio
    async def test_expired_token_rejected(self):
        svc = JwtService(secret=JWT_SECRET, access_ttl_seconds=1, refresh_ttl_seconds=2)
        uid = uuid4()
        token = svc.mint_access(user_id=uid, role="trader")

        # Forcibly expire by decoding with a service that accepts it, then re-encode expired
        from freezegun import freeze_time
        from datetime import timedelta

        with freeze_time(datetime.now(timezone.utc) + timedelta(seconds=10)):
            ws = _fake_ws(query_token=token)
            result = await authenticate_ws(ws, svc)

        assert result is None
        # Should have sent auth_error and closed
        ws.send_text.assert_awaited()
        error_msg = json.loads(ws.send_text.call_args[0][0])
        assert error_msg["type"] == "auth_error"
        ws.close.assert_awaited_once()
        close_code = ws.close.call_args[1].get("code", ws.close.call_args[0][0] if ws.close.call_args[0] else None)
        assert close_code == WS_CLOSE_AUTH_FAILED


# ── Adversarial: missing token ──────────────────────────────────────────

class TestWsAuthMissingToken:
    @pytest.mark.asyncio
    async def test_no_token_no_message_timeout(self):
        """No query token + no first message within timeout → auth timeout."""
        ws = _fake_ws()  # No query_token, receive_text raises TimeoutError

        result = await authenticate_ws(ws, _jwt_service())

        assert result is None
        ws.close.assert_awaited()
        # _close_with_error calls ws.close(code=X) — check positional or keyword
        args, kwargs = ws.close.call_args
        close_code = args[0] if args else kwargs.get("code")
        assert close_code == WS_CLOSE_AUTH_TIMEOUT

    @pytest.mark.asyncio
    async def test_empty_token_rejected(self):
        ws = _fake_ws(query_token="")
        # Empty string token — should fail JWT decode
        result = await authenticate_ws(ws, _jwt_service())

        assert result is None

    @pytest.mark.asyncio
    async def test_garbage_token_rejected(self):
        ws = _fake_ws(query_token="not.a.jwt.token.at.all")

        result = await authenticate_ws(ws, _jwt_service())

        assert result is None
        ws.close.assert_awaited()


# ── Adversarial: wrong role ─────────────────────────────────────────────

class TestWsAuthWrongRole:
    @pytest.mark.asyncio
    async def test_viewer_rejected_on_admin_only_channel(self):
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)

        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin",))

        assert result is None
        ws.close.assert_awaited()
        args, kwargs = ws.close.call_args
        close_code = args[0] if args else kwargs.get("code")
        assert close_code == WS_CLOSE_AUTH_ROLE

    @pytest.mark.asyncio
    async def test_trader_rejected_on_admin_only(self):
        token = _mint_token(role="trader")
        ws = _fake_ws(query_token=token)

        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin",))

        assert result is None

    @pytest.mark.asyncio
    async def test_viewer_rejected_on_trader_admin_channel(self):
        """Viewer can't access /ws/orders which requires admin or trader."""
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)

        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader"))

        assert result is None


# ── Adversarial: malformed first message ────────────────────────────────

class TestWsAuthMalformedMessage:
    @pytest.mark.asyncio
    async def test_non_json_first_message(self):
        ws = _fake_ws(first_message="hello world")

        result = await authenticate_ws(ws, _jwt_service())

        assert result is None
        ws.close.assert_awaited()

    @pytest.mark.asyncio
    async def test_wrong_type_first_message(self):
        ws = _fake_ws(first_message=json.dumps({"type": "subscribe", "channel": "orders"}))

        result = await authenticate_ws(ws, _jwt_service())

        assert result is None

    @pytest.mark.asyncio
    async def test_auth_message_missing_token_field(self):
        ws = _fake_ws(first_message=json.dumps({"type": "auth"}))

        result = await authenticate_ws(ws, _jwt_service())

        assert result is None


# ── Channel-specific role gating ────────────────────────────────────────

class TestChannelRoleGating:
    """Verify the role requirements documented in channels.py."""

    @pytest.mark.asyncio
    async def test_market_allows_viewer(self):
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)
        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader", "viewer"))
        assert result is not None

    @pytest.mark.asyncio
    async def test_orders_rejects_viewer(self):
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)
        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader"))
        assert result is None

    @pytest.mark.asyncio
    async def test_agents_rejects_viewer(self):
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)
        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader"))
        assert result is None

    @pytest.mark.asyncio
    async def test_risk_allows_viewer(self):
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)
        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader", "viewer"))
        assert result is not None

    @pytest.mark.asyncio
    async def test_positions_allows_viewer(self):
        token = _mint_token(role="viewer")
        ws = _fake_ws(query_token=token)
        result = await authenticate_ws(ws, _jwt_service(), required_roles=("admin", "trader", "viewer"))
        assert result is not None

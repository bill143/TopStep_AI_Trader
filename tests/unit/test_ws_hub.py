# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 4B-2 - WebSocket hub unit tests
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Unit tests for ConnectionHub and RedisPublisher."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.api_gateway.ws.hub import (
    CHANNEL_PREFIX,
    ConnectionHub,
    ClientConnection,
    RedisPublisher,
)


# ── Helpers ──────────────────────────────────────────────────────────────

def _fake_ws(*, state: str = "CONNECTED") -> MagicMock:
    """Create a mock WebSocket."""
    ws = AsyncMock()
    ws.accept = AsyncMock()
    ws.send_text = AsyncMock()
    ws.close = AsyncMock()
    ws.receive_text = AsyncMock(side_effect=asyncio.CancelledError)
    # Simulate WebSocketState.CONNECTED
    from starlette.websockets import WebSocketState
    ws.client_state = WebSocketState.CONNECTED if state == "CONNECTED" else WebSocketState.DISCONNECTED
    return ws


def _fake_redis() -> MagicMock:
    """Create a mock async Redis client.

    Note: redis.pubsub() is a synchronous method that returns an async PubSub
    object, so we use MagicMock (not AsyncMock) for pubsub() itself.
    """
    pubsub = AsyncMock()
    pubsub.subscribe = AsyncMock()
    pubsub.unsubscribe = AsyncMock()
    pubsub.close = AsyncMock()
    pubsub.get_message = AsyncMock(return_value=None)

    redis = MagicMock()
    redis.pubsub = MagicMock(return_value=pubsub)
    redis.publish = AsyncMock(return_value=1)
    redis.close = AsyncMock()
    return redis


# ── ConnectionHub tests ─────────────────────────────────────────────────

class TestConnectionHub:
    @pytest.mark.asyncio
    async def test_accept_registers_client(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws = _fake_ws()
        client = await hub.accept(ws, channel="orders", user_id="u1", role="trader")

        assert hub.client_count("orders") == 1
        assert client.user_id == "u1"
        assert client.role == "trader"
        assert client.channel == "orders"
        ws.accept.assert_awaited_once()
        await hub.stop()

    @pytest.mark.asyncio
    async def test_disconnect_removes_client(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws = _fake_ws()
        client = await hub.accept(ws, channel="orders", user_id="u1", role="trader")
        assert hub.client_count("orders") == 1

        await hub.disconnect(client)
        assert hub.client_count("orders") == 0
        await hub.stop()

    @pytest.mark.asyncio
    async def test_multiple_clients_same_channel(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws1, ws2 = _fake_ws(), _fake_ws()
        await hub.accept(ws1, channel="risk", user_id="u1", role="trader")
        await hub.accept(ws2, channel="risk", user_id="u2", role="admin")

        assert hub.client_count("risk") == 2
        assert hub.client_count() == 2
        await hub.stop()

    @pytest.mark.asyncio
    async def test_broadcast_sends_to_all_on_channel(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws1, ws2, ws3 = _fake_ws(), _fake_ws(), _fake_ws()
        await hub.accept(ws1, channel="orders", user_id="u1", role="trader")
        await hub.accept(ws2, channel="orders", user_id="u2", role="trader")
        await hub.accept(ws3, channel="risk", user_id="u3", role="viewer")

        msg = '{"type":"order_filled","id":"abc"}'
        await hub._broadcast("orders", msg)

        ws1.send_text.assert_awaited_once_with(msg)
        ws2.send_text.assert_awaited_once_with(msg)
        ws3.send_text.assert_not_awaited()
        await hub.stop()

    @pytest.mark.asyncio
    async def test_broadcast_reaps_disconnected_clients(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws_good = _fake_ws()
        ws_bad = _fake_ws()
        ws_bad.send_text.side_effect = RuntimeError("connection lost")

        await hub.accept(ws_good, channel="orders", user_id="u1", role="trader")
        await hub.accept(ws_bad, channel="orders", user_id="u2", role="trader")
        assert hub.client_count("orders") == 2

        await hub._broadcast("orders", '{"type":"test"}')

        # Bad client should be reaped
        assert hub.client_count("orders") == 1
        await hub.stop()

    @pytest.mark.asyncio
    async def test_redis_subscribe_on_first_client(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws = _fake_ws()
        await hub.accept(ws, channel="agents", user_id="u1", role="admin")

        # pubsub() always returns the same mock instance
        redis.pubsub().subscribe.assert_awaited_with(f"{CHANNEL_PREFIX}agents")
        await hub.stop()

    @pytest.mark.asyncio
    async def test_redis_unsubscribe_on_last_disconnect(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws = _fake_ws()
        client = await hub.accept(ws, channel="agents", user_id="u1", role="admin")
        await hub.disconnect(client)

        redis.pubsub().unsubscribe.assert_awaited_with(f"{CHANNEL_PREFIX}agents")
        await hub.stop()

    @pytest.mark.asyncio
    async def test_stop_closes_all_clients(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        ws1, ws2 = _fake_ws(), _fake_ws()
        await hub.accept(ws1, channel="orders", user_id="u1", role="trader")
        await hub.accept(ws2, channel="risk", user_id="u2", role="viewer")

        await hub.stop()
        assert hub.client_count() == 0

    @pytest.mark.asyncio
    async def test_client_count_total_and_per_channel(self):
        hub = ConnectionHub()
        redis = _fake_redis()
        await hub.start(redis)

        for i in range(3):
            await hub.accept(_fake_ws(), channel="orders", user_id=f"u{i}", role="trader")
        for i in range(2):
            await hub.accept(_fake_ws(), channel="risk", user_id=f"r{i}", role="viewer")

        assert hub.client_count("orders") == 3
        assert hub.client_count("risk") == 2
        assert hub.client_count() == 5
        assert hub.client_count("nonexistent") == 0
        await hub.stop()


# ── RedisPublisher tests ────────────────────────────────────────────────

class TestRedisPublisher:
    @pytest.mark.asyncio
    async def test_publish_sends_json(self):
        redis = _fake_redis()
        pub = RedisPublisher(redis)

        data = {"type": "order_filled", "symbol": "ES", "price": 5100.25}
        count = await pub.publish("orders", data)

        assert count == 1
        redis.publish.assert_awaited_once()
        call_args = redis.publish.call_args
        assert call_args[0][0] == f"{CHANNEL_PREFIX}orders"
        payload = json.loads(call_args[0][1])
        assert payload["type"] == "order_filled"
        assert payload["symbol"] == "ES"

    @pytest.mark.asyncio
    async def test_publish_channel_prefix(self):
        redis = _fake_redis()
        pub = RedisPublisher(redis)

        await pub.publish("market:ES", {"type": "candle"})
        channel_arg = redis.publish.call_args[0][0]
        assert channel_arg == f"{CHANNEL_PREFIX}market:ES"

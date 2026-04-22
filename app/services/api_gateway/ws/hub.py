# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 4B-2 - Redis pub/sub fan-out WebSocket hub
# Author: TopStep AI Trader project - Date: 2026-04-22

"""ConnectionHub: manages per-channel WebSocket connections with Redis pub/sub fan-out.

Design:
* Each WS channel (market, orders, positions, risk, agents) maps to a Redis
  pub/sub channel prefixed with ``topstep:ws:``.
* The hub maintains an in-process set of connected WebSocket clients per channel.
* When a Redis message arrives on a subscribed channel, the hub fans it out to
  all connected clients on that channel.
* Producers (risk engine, order router, agent graph) publish via ``RedisPublisher``
  — they never touch WebSocket objects directly.
* Ping/pong keepalive runs on a configurable interval (default 30s). Stale
  connections are reaped on pong timeout.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

log = logging.getLogger(__name__)

# Redis channel prefix
CHANNEL_PREFIX = "topstep:ws:"

# Keepalive interval
PING_INTERVAL_SECONDS = 30
PONG_TIMEOUT_SECONDS = 10


@dataclass(eq=False)
class ClientConnection:
    """Tracks a single WS client. Identity is by object id (not value equality)."""
    websocket: WebSocket
    user_id: str
    role: str
    channel: str
    connected_at: float = field(default_factory=time.time)
    last_pong: float = field(default_factory=time.time)

    def __hash__(self) -> int:
        return id(self)

    def __eq__(self, other: object) -> bool:
        return self is other


class ConnectionHub:
    """In-process WebSocket connection manager with Redis pub/sub fan-out.

    Usage (lifespan):
        hub = ConnectionHub()
        await hub.start(redis_client)
        ...
        await hub.stop()

    Usage (endpoint):
        await hub.accept(ws, channel="orders", user_id=..., role=...)
        # hub handles fan-out; endpoint just awaits hub.listen(client)
    """

    def __init__(self) -> None:
        self._channels: dict[str, set[ClientConnection]] = defaultdict(set)
        self._redis: Any = None  # redis.asyncio.Redis
        self._pubsub: Any = None
        self._listener_task: asyncio.Task | None = None
        self._ping_task: asyncio.Task | None = None
        self._running = False

    @property
    def channel_names(self) -> list[str]:
        return list(self._channels.keys())

    def client_count(self, channel: str | None = None) -> int:
        if channel:
            return len(self._channels.get(channel, set()))
        return sum(len(cs) for cs in self._channels.values())

    async def start(self, redis_client: Any) -> None:
        """Start Redis listener and ping loop."""
        self._redis = redis_client
        self._pubsub = redis_client.pubsub()
        self._running = True
        self._listener_task = asyncio.create_task(self._redis_listener(), name="ws-hub-redis")
        self._ping_task = asyncio.create_task(self._ping_loop(), name="ws-hub-ping")
        log.info("ws_hub started")

    async def stop(self) -> None:
        """Graceful shutdown: close all connections, cancel tasks."""
        self._running = False
        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        if self._ping_task:
            self._ping_task.cancel()
            try:
                await self._ping_task
            except asyncio.CancelledError:
                pass
        # Close all client connections
        for channel, clients in list(self._channels.items()):
            for client in list(clients):
                await self._safe_close(client)
            clients.clear()
        if self._pubsub:
            await self._pubsub.unsubscribe()
            await self._pubsub.close()
        log.info("ws_hub stopped")

    async def accept(
        self, ws: WebSocket, *, channel: str, user_id: str, role: str
    ) -> ClientConnection:
        """Accept a WS connection and register it on a channel."""
        await ws.accept()
        client = ClientConnection(
            websocket=ws, user_id=user_id, role=role, channel=channel,
        )
        self._channels[channel].add(client)

        # Subscribe to Redis channel if first client
        redis_channel = f"{CHANNEL_PREFIX}{channel}"
        if self._pubsub and len(self._channels[channel]) == 1:
            await self._pubsub.subscribe(redis_channel)
            log.info("redis_subscribed channel=%s", redis_channel)

        log.info(
            "ws_client_connected channel=%s user=%s clients=%d",
            channel, user_id, len(self._channels[channel]),
        )
        return client

    async def disconnect(self, client: ClientConnection) -> None:
        """Remove a client from its channel."""
        channel = client.channel
        self._channels[channel].discard(client)

        # Unsubscribe from Redis if no more clients
        if not self._channels[channel] and self._pubsub:
            redis_channel = f"{CHANNEL_PREFIX}{channel}"
            await self._pubsub.unsubscribe(redis_channel)
            log.info("redis_unsubscribed channel=%s", redis_channel)

        log.info(
            "ws_client_disconnected channel=%s user=%s clients=%d",
            channel, client.user_id, len(self._channels[channel]),
        )

    async def listen(self, client: ClientConnection) -> None:
        """Block receiving client messages (handles pong, ignores others).

        The main fan-out happens via Redis → _redis_listener → _broadcast.
        This loop keeps the connection alive and handles client-initiated close.
        """
        try:
            while self._running:
                data = await client.websocket.receive_text()
                # Handle client pong responses
                try:
                    msg = json.loads(data)
                    if msg.get("type") == "pong":
                        client.last_pong = time.time()
                except (json.JSONDecodeError, AttributeError):
                    pass
        except WebSocketDisconnect:
            pass
        finally:
            await self.disconnect(client)

    async def _broadcast(self, channel: str, message: str) -> None:
        """Send a message to all connected clients on a channel."""
        clients = list(self._channels.get(channel, set()))
        stale: list[ClientConnection] = []
        for client in clients:
            try:
                if client.websocket.client_state == WebSocketState.CONNECTED:
                    await client.websocket.send_text(message)
                else:
                    stale.append(client)
            except Exception:
                stale.append(client)
        for c in stale:
            await self.disconnect(c)

    async def _redis_listener(self) -> None:
        """Listen for Redis pub/sub messages and fan out to WS clients."""
        try:
            while self._running and self._pubsub:
                message = await self._pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=1.0,
                )
                if message and message["type"] == "message":
                    redis_channel = message["channel"]
                    if isinstance(redis_channel, bytes):
                        redis_channel = redis_channel.decode()
                    # Strip prefix to get logical channel name
                    channel = redis_channel.removeprefix(CHANNEL_PREFIX)
                    data = message["data"]
                    if isinstance(data, bytes):
                        data = data.decode()
                    await self._broadcast(channel, data)
        except asyncio.CancelledError:
            return
        except Exception:
            log.exception("ws_hub redis listener error")

    async def _ping_loop(self) -> None:
        """Send periodic pings and reap stale connections."""
        try:
            while self._running:
                await asyncio.sleep(PING_INTERVAL_SECONDS)
                now = time.time()
                stale: list[ClientConnection] = []
                for channel, clients in list(self._channels.items()):
                    for client in list(clients):
                        # Check pong timeout
                        if now - client.last_pong > PING_INTERVAL_SECONDS + PONG_TIMEOUT_SECONDS:
                            stale.append(client)
                            continue
                        # Send ping
                        try:
                            if client.websocket.client_state == WebSocketState.CONNECTED:
                                await client.websocket.send_text(
                                    json.dumps({"type": "ping", "ts": now})
                                )
                        except Exception:
                            stale.append(client)
                for c in stale:
                    log.info("ws_reap_stale user=%s channel=%s", c.user_id, c.channel)
                    await self.disconnect(c)
                    await self._safe_close(c)
        except asyncio.CancelledError:
            return

    async def _safe_close(self, client: ClientConnection) -> None:
        try:
            if client.websocket.client_state == WebSocketState.CONNECTED:
                await client.websocket.close(code=1000)
        except Exception:
            pass


class RedisPublisher:
    """Publish messages to WebSocket channels via Redis.

    Used by backend services (risk engine, order router, agent graph) to push
    real-time updates without touching WebSocket objects.

    Usage:
        publisher = RedisPublisher(redis_client)
        await publisher.publish("orders", {"type": "order_filled", ...})
    """

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    async def publish(self, channel: str, data: dict[str, Any]) -> int:
        """Publish a JSON message to a channel. Returns subscriber count."""
        redis_channel = f"{CHANNEL_PREFIX}{channel}"
        payload = json.dumps(data, default=str)
        count = await self._redis.publish(redis_channel, payload)
        return count

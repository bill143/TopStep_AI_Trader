# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 2 fusion architecture §A (event-driven core)
# Source repos NOT copied. Pattern-only inspiration from Backtrader's Cerebro and
# Jesse's live loop. Licence-neutral - our clean-room pub/sub.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Lightweight synchronous pub/sub event bus.

Used by the engine, strategies, risk layer, execution, and observability.
Keeping it **synchronous** on purpose: the backtest engine is deterministic
by bar, and a queue-backed async bus would add complexity for no win in that
mode. The live engine will add an asyncio wrapper later (Step 3).

Listeners are stateless from the bus's perspective; they may keep their own
state. Listener exceptions are captured and logged - never propagated back
to the publisher. This keeps a single broken observer from crashing the engine.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

log = logging.getLogger(__name__)


class EventType(str, Enum):
    CANDLE = "candle"
    SIGNAL = "signal"
    PRE_TRADE_VERDICT = "pre_trade_verdict"
    ORDER_SUBMITTED = "order_submitted"
    ORDER_FILLED = "order_filled"
    ORDER_CANCELLED = "order_cancelled"
    POSITION_OPENED = "position_opened"
    POSITION_CLOSED = "position_closed"
    EQUITY_UPDATE = "equity_update"
    RISK_ALERT = "risk_alert"
    KILL_SWITCH_TRIPPED = "kill_switch_tripped"
    ENGINE_START = "engine_start"
    ENGINE_STOP = "engine_stop"


@dataclass(frozen=True)
class Event:
    type: EventType
    payload: Any
    at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    source: str = ""


Listener = Callable[[Event], None]


class EventBus:
    """Synchronous pub/sub. Thread-safe for subscribe/publish."""

    def __init__(self) -> None:
        self._listeners: dict[EventType, list[Listener]] = {}
        self._any_listeners: list[Listener] = []
        self._lock = threading.RLock()

    def subscribe(self, event_type: EventType, listener: Listener) -> None:
        with self._lock:
            self._listeners.setdefault(event_type, []).append(listener)

    def subscribe_all(self, listener: Listener) -> None:
        """Listen to every event regardless of type - useful for audit log + telemetry."""
        with self._lock:
            self._any_listeners.append(listener)

    def unsubscribe(self, event_type: EventType, listener: Listener) -> None:
        with self._lock:
            if event_type in self._listeners:
                try:
                    self._listeners[event_type].remove(listener)
                except ValueError:
                    pass

    def publish(self, event: Event) -> None:
        with self._lock:
            type_listeners = list(self._listeners.get(event.type, ()))
            any_listeners = list(self._any_listeners)

        for listener in type_listeners + any_listeners:
            try:
                listener(event)
            except Exception:
                log.exception(
                    "Listener raised for event %s from %r", event.type, event.source
                )

    def listener_count(self, event_type: EventType | None = None) -> int:
        with self._lock:
            if event_type is None:
                return sum(len(v) for v in self._listeners.values()) + len(self._any_listeners)
            return len(self._listeners.get(event_type, [])) + len(self._any_listeners)

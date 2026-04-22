# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Synthetic OCO (cancel-before-flatten) (feature #2)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Synthetic OCO pairing for brokers without native one-cancels-other support.

Pattern
-------
When a bracket's stop or target fills, the sibling order MUST be cancelled
before any flatten/exit sequence runs. Without this guard, a stop can fire
between your cancel and your flatten - producing a double-trigger that turns
a stopped-out trade into a reversal.

Invariants enforced
-------------------
1. ``register`` pairs exactly two orders (stop + target) for a position.
2. On the first terminal event (``filled`` or ``cancelled``) for either leg,
   the sibling is cancelled *synchronously* via the broker interface.
3. Cancellation is idempotent: if the sibling is already cancelled or filled,
   we record it and move on - no exceptions.
4. Flatten hooks fire only after the sibling cancel has been attempted.
5. Double-register is refused; double-resolve is a no-op.

The broker interface is a ``Protocol`` so tests can drive it without network.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Protocol

log = logging.getLogger(__name__)


class OrderStatus(str, Enum):
    WORKING = "working"
    FILLED = "filled"
    CANCELLED = "cancelled"


class OCOEvent(str, Enum):
    """Terminal events that trigger the OCO logic."""

    STOP_FILLED = "stop_filled"
    TARGET_FILLED = "target_filled"
    STOP_CANCELLED = "stop_cancelled"
    TARGET_CANCELLED = "target_cancelled"


class OCOBroker(Protocol):
    """Minimal broker surface the OCO needs."""

    def cancel_order(self, order_id: str) -> None:
        """Cancel an order by ID. Must be idempotent - already-cancelled / already-filled
        should return without raising."""
        ...


@dataclass
class SyntheticOCOOrder:
    """One leg of an OCO pair."""

    order_id: str
    side: str  # "stop" or "target"
    status: OrderStatus = OrderStatus.WORKING


@dataclass
class _OCOPair:
    position_id: str
    stop: SyntheticOCOOrder
    target: SyntheticOCOOrder
    on_resolved: Callable[[str, OCOEvent], None] | None = None
    resolved: bool = False
    resolution_event: OCOEvent | None = None
    sibling_cancel_attempted: bool = False
    flatten_fired: bool = False
    on_flatten: Callable[[str], None] | None = None
    lock: threading.RLock = field(default_factory=threading.RLock)


class SyntheticOCO:
    """Thread-safe OCO coordinator.

    Usage
    -----
    ::

        oco = SyntheticOCO(broker)
        oco.register(
            position_id="pos-1",
            stop_order_id="sl-42",
            target_order_id="tp-42",
            on_resolved=lambda pid, ev: log.info("resolved %s %s", pid, ev),
            on_flatten=lambda pid: engine.flatten(pid),
        )

        # Later, when a broker event comes in:
        oco.handle_event("pos-1", OCOEvent.STOP_FILLED)
    """

    def __init__(self, broker: OCOBroker) -> None:
        self._broker = broker
        self._pairs: dict[str, _OCOPair] = {}
        self._lock = threading.RLock()

    # --- registration ----------------------------------------------------
    def register(
        self,
        position_id: str,
        stop_order_id: str,
        target_order_id: str,
        on_resolved: Callable[[str, OCOEvent], None] | None = None,
        on_flatten: Callable[[str], None] | None = None,
    ) -> None:
        """Pair two broker orders under one position id.

        Raises ``ValueError`` if the position already has a pair registered.
        """
        if stop_order_id == target_order_id:
            raise ValueError("stop_order_id and target_order_id must differ")

        with self._lock:
            if position_id in self._pairs:
                raise ValueError(f"OCO pair already registered for position {position_id!r}")
            pair = _OCOPair(
                position_id=position_id,
                stop=SyntheticOCOOrder(order_id=stop_order_id, side="stop"),
                target=SyntheticOCOOrder(order_id=target_order_id, side="target"),
                on_resolved=on_resolved,
                on_flatten=on_flatten,
            )
            self._pairs[position_id] = pair

    def is_registered(self, position_id: str) -> bool:
        with self._lock:
            return position_id in self._pairs

    def get_pair(self, position_id: str) -> _OCOPair | None:
        with self._lock:
            return self._pairs.get(position_id)

    # --- event handling --------------------------------------------------
    def handle_event(self, position_id: str, event: OCOEvent) -> None:
        """Record a terminal event for one leg and cancel the sibling."""
        with self._lock:
            pair = self._pairs.get(position_id)
            if pair is None:
                log.warning("OCO event for unknown position %r: %s", position_id, event)
                return

        with pair.lock:
            if pair.resolved:
                # Double-resolve: the second leg's event is the result of our
                # own cancel; acknowledge silently to keep the handler idempotent.
                log.debug(
                    "Position %s OCO already resolved (%s); ignoring event %s",
                    position_id, pair.resolution_event, event,
                )
                return

            self._apply_primary_status(pair, event)
            sibling = self._sibling_of(pair, event)
            self._cancel_sibling(pair, sibling)
            pair.resolved = True
            pair.resolution_event = event

            # Flatten ALWAYS runs AFTER the sibling cancel attempt. That ordering
            # is the whole point of this module.
            if pair.on_flatten is not None:
                try:
                    pair.on_flatten(position_id)
                except Exception:
                    log.exception("on_flatten callback raised for position %s", position_id)
                pair.flatten_fired = True

            if pair.on_resolved is not None:
                try:
                    pair.on_resolved(position_id, event)
                except Exception:
                    log.exception("on_resolved callback raised for position %s", position_id)

    def _apply_primary_status(self, pair: _OCOPair, event: OCOEvent) -> None:
        if event is OCOEvent.STOP_FILLED:
            pair.stop.status = OrderStatus.FILLED
        elif event is OCOEvent.TARGET_FILLED:
            pair.target.status = OrderStatus.FILLED
        elif event is OCOEvent.STOP_CANCELLED:
            pair.stop.status = OrderStatus.CANCELLED
        elif event is OCOEvent.TARGET_CANCELLED:
            pair.target.status = OrderStatus.CANCELLED

    @staticmethod
    def _sibling_of(pair: _OCOPair, event: OCOEvent) -> SyntheticOCOOrder:
        if event in (OCOEvent.STOP_FILLED, OCOEvent.STOP_CANCELLED):
            return pair.target
        return pair.stop

    def _cancel_sibling(self, pair: _OCOPair, sibling: SyntheticOCOOrder) -> None:
        pair.sibling_cancel_attempted = True
        if sibling.status is not OrderStatus.WORKING:
            log.debug("sibling %s already %s - idempotent skip", sibling.order_id, sibling.status)
            return
        try:
            self._broker.cancel_order(sibling.order_id)
            sibling.status = OrderStatus.CANCELLED
        except Exception:
            # Broker may already have settled the sibling; treat as cancelled
            # locally so we don't retry forever. The log is the trail for an
            # on-call human if the broker was actually down.
            log.exception(
                "broker cancel_order raised for %s; marking cancelled locally",
                sibling.order_id,
            )
            sibling.status = OrderStatus.CANCELLED

    # --- explicit cleanup -----------------------------------------------
    def discard(self, position_id: str) -> None:
        """Remove a pair without emitting events (e.g. when the engine fully closes out)."""
        with self._lock:
            self._pairs.pop(position_id, None)

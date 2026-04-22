# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - Granular broker adapter interfaces
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Abstract base classes for broker adapters.

Each interface captures one responsibility. A concrete adapter (Tradovate,
Rithmic, NinjaTrader) implements all five; PaperBroker is the reference.

The legacy ``BrokerAdapter`` (Step 4A) remains for backward compatibility.
``BrokerAdapterV2`` composes the granular interfaces into one class so the
order router can depend on a single type. Step 4B-3 will wire concrete
implementations.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Awaitable, Callable, ClassVar, Literal

from app.contracts.orders import OrderIntent
from app.execution.broker_interface import (
    BrokerAccountSnapshot,
    BrokerCancelAck,
    BrokerName,
    BrokerOrder,
    BrokerOrderAck,
    BrokerPosition,
    Quote,
    QuoteCallback,
)


# ── OrderMapper ──────────────────────────────────────────────────────────

class OrderMapper(ABC):
    """Translates between our OrderIntent and broker-native order format.

    Responsibilities:
    - Convert OrderIntent → broker-specific payload (JSON, FIX, protobuf)
    - Convert broker order responses → BrokerOrderAck
    - Handle symbol mapping (e.g., "ES" → "ESZ4" for front-month)
    """

    @abstractmethod
    def to_native(self, intent: OrderIntent, *, client_id: str) -> dict[str, Any]:
        """Convert an OrderIntent to the broker's native order payload."""

    @abstractmethod
    def from_native_ack(self, raw: dict[str, Any], *, client_id: str) -> BrokerOrderAck:
        """Convert a broker order acknowledgement to our standard BrokerOrderAck."""

    @abstractmethod
    def resolve_symbol(self, canonical_symbol: str) -> str:
        """Map a canonical symbol (e.g., 'ES') to the broker's symbol format."""


# ── QuoteStream ──────────────────────────────────────────────────────────

class QuoteStream(ABC):
    """Real-time market data subscription.

    Responsibilities:
    - Connect to the broker's streaming quote feed
    - Normalize incoming quotes to our ``Quote`` dataclass
    - Support multiple symbol subscriptions concurrently
    - Auto-reconnect on connection drops
    """

    @abstractmethod
    async def connect(self) -> None:
        """Establish the streaming connection."""

    @abstractmethod
    async def subscribe(self, symbols: list[str], callback: QuoteCallback) -> None:
        """Subscribe to real-time quotes for the given symbols."""

    @abstractmethod
    async def unsubscribe(self, symbols: list[str]) -> None:
        """Unsubscribe from symbols."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Close the streaming connection."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if the stream is currently connected."""


# ── PositionTracker ──────────────────────────────────────────────────────

class PositionTracker(ABC):
    """Position reconciliation.

    Responsibilities:
    - Fetch current positions from the broker
    - Detect position discrepancies between our DB and broker state
    - Support position snapshot + delta modes
    """

    @abstractmethod
    async def get_positions(self) -> list[BrokerPosition]:
        """Fetch all open positions from the broker."""

    @abstractmethod
    async def get_position(self, symbol: str) -> BrokerPosition | None:
        """Fetch the position for a single symbol. None if flat."""

    @abstractmethod
    async def reconcile(
        self, our_positions: list[BrokerPosition]
    ) -> list[PositionDiscrepancy]:
        """Compare our DB positions with the broker's. Return discrepancies."""


@dataclass(frozen=True)
class PositionDiscrepancy:
    """A mismatch between our position record and the broker's."""
    symbol: str
    our_qty: int
    broker_qty: int
    our_avg_price: Decimal
    broker_avg_price: Decimal
    detected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def qty_mismatch(self) -> bool:
        return self.our_qty != self.broker_qty

    @property
    def price_mismatch(self) -> bool:
        return self.our_avg_price != self.broker_avg_price


# ── FillConsumer ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class FillReport:
    """Normalized fill/execution report from the broker."""
    broker_order_id: str
    symbol: str
    qty: int
    price: Decimal
    commission: Decimal
    fill_time: datetime
    is_partial: bool = False
    remaining_qty: int = 0


FillCallback = Callable[[FillReport], Awaitable[None]]


class FillConsumer(ABC):
    """Processes fill/execution reports from the broker.

    Responsibilities:
    - Subscribe to fill notifications (WebSocket, polling, or file-based)
    - Normalize fills to our FillReport format
    - Invoke callbacks for downstream processing (P&L, position update, audit)
    """

    @abstractmethod
    async def start(self, callback: FillCallback) -> None:
        """Start consuming fills. Callback is invoked for each fill."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop consuming fills."""


# ── BrokerAdapterV2 (composed) ──────────────────────────────────────────

class BrokerAdapterV2(ABC):
    """Composed broker adapter — the v2 interface for Step 4B-3.

    Concrete adapters implement all sub-interfaces and expose them as
    properties. The order router and live engine access the composed
    interface; tests can mock individual sub-interfaces.
    """

    name: ClassVar[BrokerName]

    @abstractmethod
    async def authenticate(self, credentials: dict[str, str] | None) -> None:
        """Authenticate with the broker. None = paper mode."""

    @abstractmethod
    async def get_account(self) -> BrokerAccountSnapshot:
        """Fetch account snapshot."""

    @property
    @abstractmethod
    def order_mapper(self) -> OrderMapper:
        """Access the order mapping layer."""

    @property
    @abstractmethod
    def quote_stream(self) -> QuoteStream:
        """Access the real-time quote stream."""

    @property
    @abstractmethod
    def position_tracker(self) -> PositionTracker:
        """Access position reconciliation."""

    @property
    @abstractmethod
    def fill_consumer(self) -> FillConsumer:
        """Access fill/execution report processing."""

    @abstractmethod
    async def place_order(self, intent: OrderIntent, *, client_id: str) -> BrokerOrderAck:
        """Place an order through the full adapter pipeline."""

    @abstractmethod
    async def cancel_order(self, broker_order_id: str) -> BrokerCancelAck:
        """Cancel a working order."""

    @abstractmethod
    async def flatten_symbol(self, symbol: str) -> list[BrokerOrderAck]:
        """Close all positions in a symbol."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect all streams and clean up."""

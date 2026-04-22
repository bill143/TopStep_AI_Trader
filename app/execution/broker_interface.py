"""Broker adapter contract.

Every execution adapter (paper, Tradovate, Rithmic, NinjaTrader) implements
``BrokerAdapter``. The order router treats them as interchangeable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Awaitable, Callable, ClassVar, Literal
from uuid import UUID

from app.contracts.orders import OrderIntent
from app.services.auth.vault import DecryptedCredentials


BrokerName = Literal["paper", "tradovate", "rithmic", "ninjatrader"]


@dataclass(frozen=True)
class BrokerAccountSnapshot:
    """What the broker reports about the current account."""

    broker: BrokerName
    account_external_id: str
    balance: Decimal
    unrealized_pnl: Decimal
    realized_pnl_today: Decimal
    margin_used: Decimal
    as_of: datetime


@dataclass(frozen=True)
class BrokerPosition:
    symbol: str
    qty: int  # positive long, negative short
    avg_price: Decimal
    opened_at: datetime


@dataclass(frozen=True)
class BrokerOrder:
    broker_order_id: str
    symbol: str
    direction: Literal["long", "short"]
    qty: int
    status: Literal["pending", "working", "filled", "cancelled", "rejected"]
    limit_price: Decimal | None
    stop_price: Decimal | None
    submitted_at: datetime


@dataclass(frozen=True)
class BrokerOrderAck:
    """Immediate acknowledgement from the broker after ``place_order``."""

    intent_client_id: str
    broker_order_id: str
    accepted: bool
    status: Literal["pending", "working", "filled", "rejected"]
    rejected_reason: str | None = None
    received_at: datetime = field(default_factory=datetime.utcnow)


@dataclass(frozen=True)
class BrokerCancelAck:
    broker_order_id: str
    cancelled: bool
    reason: str | None = None


@dataclass(frozen=True)
class Quote:
    symbol: str
    bid: Decimal | None
    ask: Decimal | None
    last: Decimal | None
    ts: datetime


QuoteCallback = Callable[[Quote], Awaitable[None]]


class BrokerAdapter(ABC):
    """Async broker contract."""

    name: ClassVar[BrokerName]

    @abstractmethod
    async def authenticate(self, creds: DecryptedCredentials | None) -> None:
        """Authenticate with the broker. ``None`` creds means paper mode."""

    @abstractmethod
    async def get_account(self) -> BrokerAccountSnapshot: ...

    @abstractmethod
    async def get_positions(self) -> list[BrokerPosition]: ...

    @abstractmethod
    async def get_orders(self) -> list[BrokerOrder]: ...

    @abstractmethod
    async def place_order(self, intent: OrderIntent, *, client_id: str) -> BrokerOrderAck: ...

    @abstractmethod
    async def cancel_order(self, broker_order_id: str) -> BrokerCancelAck: ...

    @abstractmethod
    async def flatten_symbol(self, symbol: str) -> list[BrokerOrderAck]: ...

    @abstractmethod
    async def subscribe_quotes(
        self, symbols: list[str], callback: QuoteCallback
    ) -> None: ...

    @abstractmethod
    async def disconnect(self) -> None: ...


class BrokerError(RuntimeError):
    """Base exception for broker adapter failures."""


class OrderRejected(BrokerError):
    """The broker rejected the order pre-fill (not a risk-gate reject)."""

    def __init__(self, reason: str, *, intent: OrderIntent | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.intent = intent


__all__ = [
    "BrokerAdapter",
    "BrokerAccountSnapshot",
    "BrokerCancelAck",
    "BrokerError",
    "BrokerName",
    "BrokerOrder",
    "BrokerOrderAck",
    "BrokerPosition",
    "OrderRejected",
    "Quote",
    "QuoteCallback",
]


# Silence linter — UUID is imported for type-reference parity with other
# adapters that will use it when Step 4B lands.
_ = UUID

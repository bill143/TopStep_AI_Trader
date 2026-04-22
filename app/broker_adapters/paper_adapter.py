# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - PaperBroker conforming to BrokerAdapterV2 interfaces
# Author: TopStep AI Trader project - Date: 2026-04-22

"""PaperBroker v2 — reference implementation of the granular interfaces.

Wraps the existing PaperBroker and exposes it through the v2 interface.
This is a thin adapter, not a rewrite — the existing PaperBroker remains
the source of truth for paper-mode behavior.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, ClassVar

from app.broker_adapters.interfaces import (
    BrokerAdapterV2,
    FillCallback,
    FillConsumer,
    FillReport,
    OrderMapper,
    PositionDiscrepancy,
    PositionTracker,
    QuoteStream,
)
from app.contracts.orders import OrderIntent
from app.execution.broker_interface import (
    BrokerAccountSnapshot,
    BrokerCancelAck,
    BrokerName,
    BrokerOrderAck,
    BrokerPosition,
    Quote,
    QuoteCallback,
)
from app.execution.paper.paper_broker import PaperBroker, PaperBrokerConfig


class PaperOrderMapper(OrderMapper):
    """Paper mode: identity mapping — our OrderIntent IS the native format."""

    def to_native(self, intent: OrderIntent, *, client_id: str) -> dict[str, Any]:
        return {
            "client_id": client_id,
            "symbol": intent.symbol,
            "direction": intent.direction,
            "contracts": intent.contracts,
            "entry_price": str(intent.entry_price),
        }

    def from_native_ack(self, raw: dict[str, Any], *, client_id: str) -> BrokerOrderAck:
        return BrokerOrderAck(
            intent_client_id=client_id,
            broker_order_id=raw.get("broker_order_id", ""),
            accepted=raw.get("accepted", True),
            status=raw.get("status", "filled"),
        )

    def resolve_symbol(self, canonical_symbol: str) -> str:
        return canonical_symbol  # Paper mode: no symbol translation


class PaperQuoteStream(QuoteStream):
    """Delegates to the PaperBroker's built-in quote loop."""

    def __init__(self, broker: PaperBroker) -> None:
        self._broker = broker
        self._connected = False

    async def connect(self) -> None:
        self._connected = True

    async def subscribe(self, symbols: list[str], callback: QuoteCallback) -> None:
        await self._broker.subscribe_quotes(symbols, callback)

    async def unsubscribe(self, symbols: list[str]) -> None:
        pass  # Paper broker doesn't support per-symbol unsubscribe

    async def disconnect(self) -> None:
        await self._broker.disconnect()
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected


class PaperPositionTracker(PositionTracker):
    """Reads positions from the PaperBroker's in-memory state."""

    def __init__(self, broker: PaperBroker) -> None:
        self._broker = broker

    async def get_positions(self) -> list[BrokerPosition]:
        return await self._broker.get_positions()

    async def get_position(self, symbol: str) -> BrokerPosition | None:
        positions = await self._broker.get_positions()
        for p in positions:
            if p.symbol == symbol:
                return p
        return None

    async def reconcile(
        self, our_positions: list[BrokerPosition]
    ) -> list[PositionDiscrepancy]:
        broker_positions = await self.get_positions()
        broker_by_sym = {p.symbol: p for p in broker_positions}
        our_by_sym = {p.symbol: p for p in our_positions}

        discrepancies: list[PositionDiscrepancy] = []
        all_symbols = set(broker_by_sym) | set(our_by_sym)
        for sym in all_symbols:
            ours = our_by_sym.get(sym)
            theirs = broker_by_sym.get(sym)
            our_qty = ours.qty if ours else 0
            broker_qty = theirs.qty if theirs else 0
            our_price = ours.avg_price if ours else Decimal("0")
            broker_price = theirs.avg_price if theirs else Decimal("0")
            if our_qty != broker_qty or our_price != broker_price:
                discrepancies.append(PositionDiscrepancy(
                    symbol=sym,
                    our_qty=our_qty,
                    broker_qty=broker_qty,
                    our_avg_price=our_price,
                    broker_avg_price=broker_price,
                ))
        return discrepancies


class PaperFillConsumer(FillConsumer):
    """Paper fills are synchronous (instant-fill), so no streaming needed."""

    def __init__(self) -> None:
        self._callback: FillCallback | None = None
        self._running = False

    async def start(self, callback: FillCallback) -> None:
        self._callback = callback
        self._running = True

    async def stop(self) -> None:
        self._running = False
        self._callback = None

    async def on_fill(self, report: FillReport) -> None:
        """Called internally by the adapter after a paper fill."""
        if self._callback and self._running:
            await self._callback(report)


class PaperBrokerV2(BrokerAdapterV2):
    """PaperBroker conforming to BrokerAdapterV2.

    Wraps the existing PaperBroker and exposes granular sub-interfaces.
    """

    name: ClassVar[BrokerName] = "paper"

    def __init__(self, config: PaperBrokerConfig | None = None) -> None:
        self._broker = PaperBroker(config=config)
        self._order_mapper = PaperOrderMapper()
        self._quote_stream = PaperQuoteStream(self._broker)
        self._position_tracker = PaperPositionTracker(self._broker)
        self._fill_consumer = PaperFillConsumer()

    async def authenticate(self, credentials: dict[str, str] | None) -> None:
        await self._broker.authenticate(None)

    async def get_account(self) -> BrokerAccountSnapshot:
        return await self._broker.get_account()

    @property
    def order_mapper(self) -> OrderMapper:
        return self._order_mapper

    @property
    def quote_stream(self) -> QuoteStream:
        return self._quote_stream

    @property
    def position_tracker(self) -> PositionTracker:
        return self._position_tracker

    @property
    def fill_consumer(self) -> FillConsumer:
        return self._fill_consumer

    async def place_order(self, intent: OrderIntent, *, client_id: str) -> BrokerOrderAck:
        ack = await self._broker.place_order(intent, client_id=client_id)
        # Notify fill consumer
        if ack.accepted and ack.status == "filled" and isinstance(self._fill_consumer, PaperFillConsumer):
            report = FillReport(
                broker_order_id=ack.broker_order_id,
                symbol=intent.symbol,
                qty=intent.contracts,
                price=intent.entry_price,
                commission=Decimal("1.20"),
                fill_time=datetime.now(timezone.utc),
            )
            await self._fill_consumer.on_fill(report)
        return ack

    async def cancel_order(self, broker_order_id: str) -> BrokerCancelAck:
        return await self._broker.cancel_order(broker_order_id)

    async def flatten_symbol(self, symbol: str) -> list[BrokerOrderAck]:
        return await self._broker.flatten_symbol(symbol)

    async def disconnect(self) -> None:
        await self._fill_consumer.stop()
        await self._quote_stream.disconnect()
        await self._broker.disconnect()

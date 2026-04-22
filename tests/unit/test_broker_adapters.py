# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - Broker adapter interface tests
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Tests for broker adapter interfaces and PaperBrokerV2 reference implementation."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.broker_adapters.interfaces import (
    BrokerAdapterV2,
    FillReport,
    OrderMapper,
    PositionDiscrepancy,
    PositionTracker,
    QuoteStream,
)
from app.broker_adapters.paper_adapter import (
    PaperBrokerV2,
    PaperFillConsumer,
    PaperOrderMapper,
    PaperPositionTracker,
    PaperQuoteStream,
)
from app.contracts.orders import OrderIntent
from app.execution.broker_interface import BrokerPosition


def _intent(symbol="ES", direction="long", contracts=1) -> OrderIntent:
    return OrderIntent(
        run_id=uuid4(),
        account_id=uuid4(),
        symbol=symbol,
        direction=direction,
        contracts=contracts,
        entry_price=Decimal("5100.25"),
        stop_ticks=20,
        take_profit_ticks=40,
        source="manual",
        emitted_at=datetime.now(timezone.utc),
    )


class TestPaperOrderMapper:
    def test_to_native(self):
        mapper = PaperOrderMapper()
        result = mapper.to_native(_intent(), client_id="cli-1")
        assert result["client_id"] == "cli-1"
        assert result["symbol"] == "ES"
        assert result["direction"] == "long"

    def test_resolve_symbol_identity(self):
        mapper = PaperOrderMapper()
        assert mapper.resolve_symbol("ES") == "ES"
        assert mapper.resolve_symbol("NQ") == "NQ"

    def test_from_native_ack(self):
        mapper = PaperOrderMapper()
        ack = mapper.from_native_ack(
            {"broker_order_id": "paper-123", "accepted": True, "status": "filled"},
            client_id="cli-1",
        )
        assert ack.intent_client_id == "cli-1"
        assert ack.broker_order_id == "paper-123"
        assert ack.accepted is True


class TestPaperBrokerV2:
    @pytest.mark.asyncio
    async def test_authenticate(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)  # Paper mode

    @pytest.mark.asyncio
    async def test_get_account(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)
        snapshot = await adapter.get_account()
        assert snapshot.broker == "paper"
        assert snapshot.balance == Decimal("50000")

    @pytest.mark.asyncio
    async def test_place_order(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)
        ack = await adapter.place_order(_intent(), client_id="test-1")
        assert ack.accepted is True
        assert ack.status == "filled"

    @pytest.mark.asyncio
    async def test_sub_interfaces_accessible(self):
        adapter = PaperBrokerV2()
        assert isinstance(adapter.order_mapper, OrderMapper)
        assert isinstance(adapter.quote_stream, QuoteStream)
        assert isinstance(adapter.position_tracker, PositionTracker)
        assert isinstance(adapter.fill_consumer, PaperFillConsumer)

    @pytest.mark.asyncio
    async def test_fill_consumer_notified(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)

        fills: list[FillReport] = []

        async def on_fill(f: FillReport) -> None:
            fills.append(f)

        await adapter.fill_consumer.start(on_fill)
        await adapter.place_order(_intent(), client_id="fill-test")
        assert len(fills) == 1
        assert fills[0].symbol == "ES"

    @pytest.mark.asyncio
    async def test_cancel_order(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)
        ack = await adapter.cancel_order("nonexistent")
        assert ack.cancelled is False

    @pytest.mark.asyncio
    async def test_disconnect(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)
        await adapter.disconnect()  # Should not raise


class TestPositionTracker:
    @pytest.mark.asyncio
    async def test_no_positions(self):
        adapter = PaperBrokerV2()
        positions = await adapter.position_tracker.get_positions()
        assert positions == []

    @pytest.mark.asyncio
    async def test_get_position_after_trade(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)
        await adapter.place_order(_intent(symbol="NQ"), client_id="pos-1")
        pos = await adapter.position_tracker.get_position("NQ")
        assert pos is not None
        assert pos.symbol == "NQ"
        assert pos.qty > 0

    @pytest.mark.asyncio
    async def test_reconcile_no_discrepancy(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)
        await adapter.place_order(_intent(), client_id="rec-1")

        broker_positions = await adapter.position_tracker.get_positions()
        discrepancies = await adapter.position_tracker.reconcile(broker_positions)
        assert discrepancies == []

    @pytest.mark.asyncio
    async def test_reconcile_detects_discrepancy(self):
        adapter = PaperBrokerV2()
        await adapter.authenticate(None)
        await adapter.place_order(_intent(), client_id="rec-2")

        # Our DB says different qty
        fake_our = [BrokerPosition(symbol="ES", qty=5, avg_price=Decimal("5100"), opened_at=datetime.now(timezone.utc))]
        discrepancies = await adapter.position_tracker.reconcile(fake_our)
        assert len(discrepancies) == 1
        assert discrepancies[0].qty_mismatch is True


class TestPositionDiscrepancy:
    def test_qty_mismatch(self):
        d = PositionDiscrepancy(
            symbol="ES", our_qty=2, broker_qty=1,
            our_avg_price=Decimal("5000"), broker_avg_price=Decimal("5000"),
        )
        assert d.qty_mismatch is True
        assert d.price_mismatch is False

    def test_price_mismatch(self):
        d = PositionDiscrepancy(
            symbol="ES", our_qty=1, broker_qty=1,
            our_avg_price=Decimal("5000"), broker_avg_price=Decimal("5001"),
        )
        assert d.qty_mismatch is False
        assert d.price_mismatch is True

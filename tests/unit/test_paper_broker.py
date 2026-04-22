"""Unit tests for the PaperBroker adapter."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.contracts.orders import OrderIntent
from app.execution.paper.paper_broker import PaperBroker, PaperBrokerConfig


def _intent(
    direction: str = "long",
    contracts: int = 1,
    symbol: str = "MES",
    entry: Decimal = Decimal("5000"),
) -> OrderIntent:
    return OrderIntent(
        run_id=uuid4(),
        account_id=uuid4(),
        symbol=symbol,
        direction=direction,  # type: ignore[arg-type]
        contracts=contracts,
        entry_price=entry,
        stop_ticks=8,
        take_profit_ticks=16,
        source="agent",
        emitted_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
class TestPaperBroker:
    async def test_authenticate_is_noop(self):
        pb = PaperBroker()
        await pb.authenticate(None)
        assert pb._authenticated is True  # type: ignore[attr-defined]

    async def test_place_long_updates_position(self):
        pb = PaperBroker()
        pb.register_symbol(
            "MES",
            tick_size=Decimal("0.25"),
            tick_value=Decimal("1.25"),
            commission_per_contract=Decimal("0.74"),
        )
        ack = await pb.place_order(_intent("long", 2), client_id="cli-1")
        assert ack.accepted
        assert ack.status == "filled"
        pos = await pb.get_positions()
        assert len(pos) == 1
        assert pos[0].qty == 2
        # slippage adds one tick on long entry: 5000 + 0.25 = 5000.25
        assert pos[0].avg_price == Decimal("5000.25")

    async def test_place_short_updates_position(self):
        pb = PaperBroker()
        pb.register_symbol(
            "MES",
            tick_size=Decimal("0.25"),
            tick_value=Decimal("1.25"),
            commission_per_contract=Decimal("0.74"),
        )
        ack = await pb.place_order(_intent("short", 1), client_id="cli-2")
        assert ack.accepted
        pos = await pb.get_positions()
        assert pos[0].qty == -1
        assert pos[0].avg_price == Decimal("4999.75")  # -1 tick slippage

    async def test_flatten_closes_position(self):
        pb = PaperBroker()
        pb.register_symbol(
            "MES",
            tick_size=Decimal("0.25"),
            tick_value=Decimal("1.25"),
            commission_per_contract=Decimal("0.74"),
        )
        await pb.place_order(_intent("long", 1), client_id="cli-3")
        acks = await pb.flatten_symbol("MES")
        assert len(acks) == 1
        pos = await pb.get_positions()
        assert pos == []

    async def test_cancel_unknown_returns_false(self):
        pb = PaperBroker()
        ack = await pb.cancel_order("does-not-exist")
        assert ack.cancelled is False
        assert "unknown" in (ack.reason or "")

    async def test_get_account_snapshot(self):
        pb = PaperBroker(starting_balance=Decimal("50000"))
        snap = await pb.get_account()
        assert snap.broker == "paper"
        assert snap.balance == Decimal("50000")

    async def test_opposite_direction_closes_net(self):
        pb = PaperBroker()
        pb.register_symbol(
            "MES",
            tick_size=Decimal("0.25"),
            tick_value=Decimal("1.25"),
            commission_per_contract=Decimal("0.74"),
        )
        await pb.place_order(_intent("long", 2), client_id="c1")
        await pb.place_order(_intent("short", 2), client_id="c2")
        pos = await pb.get_positions()
        assert pos == []

    async def test_fill_latency_respected(self):
        pb = PaperBroker(config=PaperBrokerConfig(fill_latency_ms=20))
        pb.register_symbol(
            "MES", tick_size=Decimal("0.25"), tick_value=Decimal("1.25"),
            commission_per_contract=Decimal("0.74"),
        )
        import time as _t

        t0 = _t.monotonic()
        await pb.place_order(_intent("long", 1), client_id="c1")
        elapsed_ms = (_t.monotonic() - t0) * 1000
        assert elapsed_ms >= 15  # allow a little scheduler noise under 20ms target

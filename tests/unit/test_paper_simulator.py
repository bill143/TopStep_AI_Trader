# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §E - paper broker
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for the paper broker simulator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from data.feeds.stale_bar_guard import Bar
from data.instruments.instrument_catalog import Instrument
from execution.paper.simulator import (
    BrokerSimulator,
    Fill,
    FillKind,
    SimConfig,
)


@pytest.fixture
def mes() -> Instrument:
    return Instrument.model_validate({
        "symbol": "MES",
        "cme_symbol": "MES",
        "description": "Micro E-mini S&P 500",
        "asset_class": "equity_index",
        "tick_size": "0.25",
        "tick_value": "1.25",
        "contract_size": "5",
        "session_open": "17:00",
        "session_close": "16:00",
        "rth_open": "08:30",
        "rth_close": "15:00",
        "initial_margin": "1650",
        "day_margin": "50",
        "min_stop_ticks": "4",
    })


def _bar(open_p: str, high: str, low: str, close: str, ts_offset: int = 0,
         symbol: str = "MES") -> Bar:
    return Bar(
        symbol=symbol, timeframe_minutes=1,
        timestamp=datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc) + timedelta(minutes=ts_offset),
        open=Decimal(open_p), high=Decimal(high), low=Decimal(low), close=Decimal(close),
        volume=Decimal("100"),
    )


class TestConstruction:
    def test_rejects_zero_equity(self, mes):
        with pytest.raises(ValueError):
            BrokerSimulator(mes, starting_equity=Decimal("0"))


class TestEntryBasics:
    def test_long_entry(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        fill = sim.submit_entry(
            symbol="MES", direction="long", qty=1,
            entry_price=Decimal("5000"), stop_ticks=8, tp_ticks=16,
            at=datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc),
        )
        assert fill.kind is FillKind.ENTRY
        # slippage 1 tick up for long
        assert fill.price == Decimal("5000.25")
        assert sim.open_qty == 1

    def test_short_entry_uses_lower_slippage(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        fill = sim.submit_entry(
            symbol="MES", direction="short", qty=1,
            entry_price=Decimal("5000"), stop_ticks=8, tp_ticks=16,
            at=datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc),
        )
        assert fill.price == Decimal("4999.75")

    def test_double_entry_rejected(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        with pytest.raises(RuntimeError):
            sim.submit_entry("MES", "long", 1, Decimal("5001"), 8, 16,
                             datetime(2026, 4, 21, 13, 31, tzinfo=timezone.utc))

    def test_bad_qty(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        with pytest.raises(ValueError):
            sim.submit_entry("MES", "long", 0, Decimal("5000"), 8, 16,
                             datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))

    def test_bad_direction(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        with pytest.raises(ValueError):
            sim.submit_entry("MES", "sideways", 1, Decimal("5000"), 8, 16,
                             datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))

    def test_bad_symbol(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        with pytest.raises(ValueError):
            sim.submit_entry("MNQ", "long", 1, Decimal("5000"), 8, 16,
                             datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))


class TestOnBar:
    def test_tp_fill_on_favourable_bar_long(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        # Entry was 5000.25; TP is entry + 16 ticks * 0.25 = 5004.25
        bar = _bar("5000.50", "5004.50", "5000.00", "5004.30", ts_offset=1)
        fills = sim.on_bar(bar)
        assert len(fills) == 1
        assert fills[0].kind is FillKind.TAKE_PROFIT
        # PnL = 16 ticks * $1.25 = $20, minus $1.50 commission
        assert fills[0].pnl == Decimal("18.50")

    def test_sl_fill_on_adverse_bar_long(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        # Entry 5000.25; SL at 5000.25 - 8 ticks * 0.25 = 4998.25
        bar = _bar("5000.00", "5000.50", "4998.00", "4998.50", ts_offset=1)
        fills = sim.on_bar(bar)
        assert len(fills) == 1
        assert fills[0].kind is FillKind.STOP_LOSS
        # Loss = 8 ticks * $1.25 = -$10, minus $1.50 commission = -$11.50
        assert fills[0].pnl == Decimal("-11.50")

    def test_both_triggers_sl_first_default(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        bar = _bar("5000.00", "5004.50", "4998.00", "5000.00", ts_offset=1)
        fills = sim.on_bar(bar)
        assert fills[0].kind is FillKind.STOP_LOSS

    def test_both_triggers_tp_first_when_configured(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"),
                              config=SimConfig(sl_first=False))
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        bar = _bar("5000.00", "5004.50", "4998.00", "5000.00", ts_offset=1)
        fills = sim.on_bar(bar)
        assert fills[0].kind is FillKind.TAKE_PROFIT

    def test_no_fill_when_bar_in_range(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        bar = _bar("5000.00", "5002.00", "4999.00", "5001.00", ts_offset=1)
        assert sim.on_bar(bar) == []

    def test_short_tp_and_sl(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "short", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        # Entry short at 4999.75; SL at 4999.75 + 2 = 5001.75
        bar = _bar("5000.00", "5002.00", "5000.00", "5001.80", ts_offset=1)
        fills = sim.on_bar(bar)
        assert fills[0].kind is FillKind.STOP_LOSS

    def test_no_open_no_fills(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        bar = _bar("5000", "5010", "4990", "5005", ts_offset=1)
        assert sim.on_bar(bar) == []


class TestManualExit:
    def test_manual_exit_long(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        fill = sim.manual_exit(Decimal("5002.00"),
                               datetime(2026, 4, 21, 13, 40, tzinfo=timezone.utc))
        assert fill.kind is FillKind.MANUAL_EXIT
        # Entry was 5000.25, exit 5002.00 -> +1.75 = 7 ticks * $1.25 = $8.75, minus $1.50
        assert fill.pnl == Decimal("7.25")

    def test_manual_exit_when_flat_raises(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        with pytest.raises(RuntimeError):
            sim.manual_exit(Decimal("5000"), datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))


class TestCallbacks:
    def test_on_fill_called(self, mes):
        seen: list[Fill] = []
        sim = BrokerSimulator(mes, Decimal("50000"), on_fill=seen.append)
        sim.submit_entry("MES", "long", 1, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        bar = _bar("5000.00", "5005.00", "4999.00", "5004.50", ts_offset=1)
        sim.on_bar(bar)
        assert len(seen) == 2  # entry + tp
        assert seen[0].kind is FillKind.ENTRY
        assert seen[1].kind is FillKind.TAKE_PROFIT


class TestEquityAndPnL:
    def test_equity_tracks_realised(self, mes):
        sim = BrokerSimulator(mes, Decimal("50000"))
        sim.submit_entry("MES", "long", 2, Decimal("5000"), 8, 16,
                         datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc))
        bar = _bar("5000.00", "5005.00", "4999.00", "5004.50", ts_offset=1)
        sim.on_bar(bar)
        # 2 contracts, 16 ticks profit per contract: 2 * 16 * $1.25 = $40
        # minus 2 * $1.50 commission = $37
        assert sim.realised_pnl == Decimal("37.00")
        assert sim.equity == Decimal("50037.00")

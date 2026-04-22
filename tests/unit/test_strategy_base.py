# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §B - StrategyBase
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for StrategyBase + ComposedStrategy."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from app.core.strategy_base import (
    ComposedStrategy,
    Signal,
    SignalType,
    StrategyBase,
    StrategyContext,
)
from data.feeds.stale_bar_guard import Bar


def _ctx(qty: int = 0, symbol: str = "NQ") -> StrategyContext:
    bar = Bar(
        symbol=symbol,
        timeframe_minutes=1,
        timestamp=datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc),
        open=Decimal("20000"),
        high=Decimal("20005"),
        low=Decimal("19995"),
        close=Decimal("20002"),
        volume=Decimal("100"),
    )
    return StrategyContext(
        bar=bar, symbol=symbol, timeframe_minutes=1,
        open_position_qty=qty, equity=Decimal("50000"),
    )


class BullStrategy(ComposedStrategy):
    strategy_id = "bull"

    def should_long(self, ctx):
        return True


class BearStrategy(ComposedStrategy):
    strategy_id = "bear"

    def should_short(self, ctx):
        return True


class TestStrategyBaseDefaults:
    def test_on_candle_defaults_to_hold(self):
        s = StrategyBase("x")
        assert s.on_candle(_ctx()).type is SignalType.HOLD

    def test_default_stop_and_tp_ticks(self):
        s = StrategyBase("x")
        assert s.stop_loss_ticks(_ctx()) == 8
        assert s.take_profit_ticks(_ctx()) == 16

    def test_default_confirms_true(self):
        s = StrategyBase("x")
        sig = Signal(type=SignalType.ENTER_LONG, symbol="NQ")
        assert s.confirm_entry(_ctx(), sig) is True
        assert s.confirm_exit(_ctx(), sig) is True

    def test_default_post_fill_hooks_noop(self):
        s = StrategyBase("x")
        # These are no-ops; just ensure they don't raise.
        s.on_open_position(_ctx(), Decimal("20000"), 1)
        s.on_close_position(_ctx(), Decimal("20010"), Decimal("50"))
        s.on_stop_loss(_ctx(), Decimal("19990"), Decimal("-50"))
        s.on_take_profit(_ctx(), Decimal("20020"), Decimal("100"))


class TestComposedStrategy:
    def test_flat_bull_goes_long(self):
        sig = BullStrategy().on_candle(_ctx())
        assert sig.type is SignalType.ENTER_LONG
        assert sig.stop_ticks == 8
        assert sig.take_profit_ticks == 16

    def test_flat_bear_goes_short(self):
        sig = BearStrategy().on_candle(_ctx())
        assert sig.type is SignalType.ENTER_SHORT

    def test_flat_no_signal_is_hold(self):
        class Quiet(ComposedStrategy):
            strategy_id = "quiet"

        assert Quiet().on_candle(_ctx()).type is SignalType.HOLD

    def test_long_then_short_signal_exits(self):
        class FlipToShort(ComposedStrategy):
            strategy_id = "flip"

            def should_short(self, ctx):
                return True

        sig = FlipToShort().on_candle(_ctx(qty=1))
        assert sig.type is SignalType.EXIT

    def test_short_then_long_signal_exits(self):
        class FlipToLong(ComposedStrategy):
            strategy_id = "flip"

            def should_long(self, ctx):
                return True

        sig = FlipToLong().on_candle(_ctx(qty=-1))
        assert sig.type is SignalType.EXIT

    def test_strategy_id_override_via_ctor(self):
        s = BullStrategy(strategy_id="custom")
        assert s.strategy_id == "custom"

    def test_in_position_long_hold_when_no_exit_signal(self):
        sig = BullStrategy().on_candle(_ctx(qty=1))
        assert sig.type is SignalType.HOLD  # already long, no short signal, hold

    def test_in_position_short_hold_when_no_exit_signal(self):
        sig = BearStrategy().on_candle(_ctx(qty=-1))
        assert sig.type is SignalType.HOLD

# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Extend-TP-on-close (feature #4)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for the extend-TP-on-close ratchet."""

from __future__ import annotations

from decimal import Decimal

import pytest

from strategies.primitives.extend_tp_on_close import (
    BarClose,
    ExtendTpOnClose,
    TradeDirection,
)


def bar(price: str) -> BarClose:
    return BarClose(symbol="MES", close_price=Decimal(price))


class TestConstruction:
    def test_bad_tick_size(self):
        with pytest.raises(ValueError):
            ExtendTpOnClose(
                direction=TradeDirection.LONG,
                initial_tp_price=Decimal("5000"),
                tick_size=Decimal("0"),
                advance_ticks=4,
            )

    def test_zero_advance_ticks(self):
        with pytest.raises(ValueError):
            ExtendTpOnClose(
                direction=TradeDirection.LONG,
                initial_tp_price=Decimal("5000"),
                tick_size=Decimal("0.25"),
                advance_ticks=0,
            )

    def test_negative_max_advances(self):
        with pytest.raises(ValueError):
            ExtendTpOnClose(
                direction=TradeDirection.LONG,
                initial_tp_price=Decimal("5000"),
                tick_size=Decimal("0.25"),
                advance_ticks=4,
                max_advances=-1,
            )


class TestLongAdvance:
    def test_first_advance_on_breach(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5010.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
        )
        adv = ratchet.evaluate(bar("5010.00"))
        assert adv is not None
        assert adv.old_tp_price == Decimal("5010.00")
        assert adv.new_tp_price == Decimal("5011.00")  # +4 ticks * 0.25
        assert adv.advance_number == 1
        assert ratchet.current_tp_price == Decimal("5011.00")

    def test_no_advance_when_below_tp(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5010.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
        )
        assert ratchet.evaluate(bar("5009.75")) is None
        assert ratchet.current_tp_price == Decimal("5010.00")
        assert ratchet.advance_count == 0

    def test_tp_never_retreats(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5010.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
        )
        ratchet.evaluate(bar("5010.00"))  # TP -> 5011.00
        ratchet.evaluate(bar("4950.00"))  # weak bar -> no change
        assert ratchet.current_tp_price == Decimal("5011.00")

    def test_max_advances_cap(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5000.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
            max_advances=3,
        )
        ratchet.evaluate(bar("5000.00"))  # 1 -> 5001.00
        ratchet.evaluate(bar("5001.00"))  # 2 -> 5002.00
        ratchet.evaluate(bar("5002.00"))  # 3 -> 5003.00
        assert ratchet.is_capped
        adv = ratchet.evaluate(bar("5003.00"))
        assert adv is None
        assert ratchet.current_tp_price == Decimal("5003.00")

    def test_exact_tp_match_triggers_advance(self):
        # Bar closed AT tp - counts as beyond.
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5010.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
        )
        assert ratchet.evaluate(bar("5010.00")) is not None


class TestShortAdvance:
    def test_first_advance_moves_down(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.SHORT,
            initial_tp_price=Decimal("4990.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
        )
        adv = ratchet.evaluate(bar("4990.00"))
        assert adv is not None
        assert adv.new_tp_price == Decimal("4989.00")  # -4 ticks

    def test_no_advance_when_above_tp(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.SHORT,
            initial_tp_price=Decimal("4990.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
        )
        assert ratchet.evaluate(bar("4990.25")) is None

    def test_short_cap(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.SHORT,
            initial_tp_price=Decimal("4990.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
            max_advances=2,
        )
        ratchet.evaluate(bar("4990.00"))  # 1
        ratchet.evaluate(bar("4989.00"))  # 2
        assert ratchet.is_capped
        assert ratchet.evaluate(bar("4988.00")) is None


class TestReset:
    def test_reset_restores_initial(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5010.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
        )
        ratchet.evaluate(bar("5010.00"))
        ratchet.evaluate(bar("5011.00"))
        ratchet.reset()
        assert ratchet.current_tp_price == Decimal("5010.00")
        assert ratchet.advance_count == 0

    def test_advances_remaining(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5010.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
            max_advances=3,
        )
        assert ratchet.advances_remaining == 3
        ratchet.evaluate(bar("5010.00"))
        assert ratchet.advances_remaining == 2


class TestZeroCapDegenerate:
    def test_max_advances_zero_never_advances(self):
        ratchet = ExtendTpOnClose(
            direction=TradeDirection.LONG,
            initial_tp_price=Decimal("5010.00"),
            tick_size=Decimal("0.25"),
            advance_ticks=4,
            max_advances=0,
        )
        assert ratchet.is_capped
        assert ratchet.evaluate(bar("5010.00")) is None

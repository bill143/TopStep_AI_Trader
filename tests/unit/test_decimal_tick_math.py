# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: TopStep instrument catalog + decimal tick math (feature #10)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for decimal_tick_math primitives."""

from __future__ import annotations

from decimal import Decimal

import pytest

from data.instruments.decimal_tick_math import (
    TickMath,
    dollars_to_ticks,
    price_to_ticks,
    round_to_tick,
    ticks_to_dollars,
    ticks_to_price,
)


class TestRoundToTick:
    def test_half_up_snaps_up_on_exact_half(self):
        assert round_to_tick(Decimal("0.125"), Decimal("0.25")) == Decimal("0.25")

    def test_rounds_down_when_under_half(self):
        assert round_to_tick(Decimal("0.124"), Decimal("0.25")) == Decimal("0")

    def test_exact_multiple_unchanged(self):
        assert round_to_tick(Decimal("5000.25"), Decimal("0.25")) == Decimal("5000.25")

    def test_accepts_string_price(self):
        assert round_to_tick("1234.567", "0.01") == Decimal("1234.57")

    def test_rejects_float_price(self):
        with pytest.raises(TypeError):
            round_to_tick(1234.567, Decimal("0.01"))  # type: ignore[arg-type]

    def test_rejects_zero_tick(self):
        with pytest.raises(ValueError):
            round_to_tick(Decimal("100"), Decimal("0"))

    def test_rejects_negative_tick(self):
        with pytest.raises(ValueError):
            round_to_tick(Decimal("100"), Decimal("-0.25"))

    def test_malformed_string_price_raises(self):
        with pytest.raises(ValueError):
            round_to_tick("not-a-number", Decimal("0.25"))


class TestPriceToTicks:
    def test_zero_distance_is_zero_ticks(self):
        assert price_to_ticks(Decimal("0"), Decimal("0.25")) == 0

    def test_positive_distance(self):
        assert price_to_ticks(Decimal("2.00"), Decimal("0.25")) == 8

    def test_negative_distance_returns_negative(self):
        assert price_to_ticks(Decimal("-2.00"), Decimal("0.25")) == -8

    def test_sub_tick_rounds_half_up(self):
        assert price_to_ticks(Decimal("0.125"), Decimal("0.25")) == 1

    def test_integer_distance_accepted(self):
        assert price_to_ticks(5, Decimal("0.25")) == 20

    def test_rejects_zero_tick(self):
        with pytest.raises(ValueError):
            price_to_ticks(Decimal("5"), Decimal("0"))


class TestTicksToPrice:
    def test_long_stop_below_entry(self):
        result = ticks_to_price("5000", 4, "0.25", is_long=True, is_stop=True)
        assert result == Decimal("4999.00")

    def test_long_target_above_entry(self):
        result = ticks_to_price("5000", 4, "0.25", is_long=True, is_stop=False)
        assert result == Decimal("5001.00")

    def test_short_stop_above_entry(self):
        result = ticks_to_price("5000", 4, "0.25", is_long=False, is_stop=True)
        assert result == Decimal("5001.00")

    def test_short_target_below_entry(self):
        result = ticks_to_price("5000", 4, "0.25", is_long=False, is_stop=False)
        assert result == Decimal("4999.00")

    def test_zero_ticks_returns_entry(self):
        assert ticks_to_price("5000.25", 0, "0.25", is_long=True, is_stop=True) == Decimal("5000.25")

    def test_negative_ticks_raise(self):
        with pytest.raises(ValueError):
            ticks_to_price("5000", -1, "0.25", is_long=True, is_stop=True)

    def test_bad_tick_size_raises(self):
        with pytest.raises(ValueError):
            ticks_to_price("5000", 4, "0", is_long=True, is_stop=True)


class TestDollarConversions:
    def test_dollars_to_ticks_exact(self):
        assert dollars_to_ticks(Decimal("25"), Decimal("1.25")) == 20

    def test_dollars_to_ticks_rounds_up_on_half(self):
        assert dollars_to_ticks(Decimal("0.625"), Decimal("1.25")) == 1

    def test_dollars_to_ticks_zero(self):
        assert dollars_to_ticks(Decimal("0"), Decimal("1.25")) == 0

    def test_dollars_to_ticks_negative(self):
        assert dollars_to_ticks(Decimal("-25"), Decimal("1.25")) == -20

    def test_ticks_to_dollars(self):
        assert ticks_to_dollars(20, Decimal("1.25")) == Decimal("25.00")

    def test_ticks_to_dollars_rejects_zero_value(self):
        with pytest.raises(ValueError):
            ticks_to_dollars(20, Decimal("0"))

    def test_dollars_to_ticks_rejects_zero_value(self):
        with pytest.raises(ValueError):
            dollars_to_ticks(Decimal("25"), Decimal("0"))


class TestTickMathFacade:
    def test_constructs_mes(self):
        tm = TickMath(tick_size=Decimal("0.25"), tick_value=Decimal("1.25"))
        assert tm.tick_size == Decimal("0.25")

    def test_rejects_bad_tick_size(self):
        with pytest.raises(ValueError):
            TickMath(tick_size=Decimal("0"), tick_value=Decimal("1.25"))

    def test_rejects_bad_tick_value(self):
        with pytest.raises(ValueError):
            TickMath(tick_size=Decimal("0.25"), tick_value=Decimal("0"))

    def test_round_round_trip(self):
        tm = TickMath(tick_size=Decimal("0.25"), tick_value=Decimal("1.25"))
        assert tm.round(Decimal("5000.33")) == Decimal("5000.25")

    def test_ticks_between(self):
        tm = TickMath(tick_size=Decimal("0.25"), tick_value=Decimal("1.25"))
        assert tm.ticks_between(Decimal("5000"), Decimal("5010")) == 40
        assert tm.ticks_between(Decimal("5010"), Decimal("5000")) == -40

    def test_stop_and_target_prices(self):
        tm = TickMath(tick_size=Decimal("0.25"), tick_value=Decimal("1.25"))
        assert tm.stop_price(Decimal("5000"), 8, is_long=True) == Decimal("4998.00")
        assert tm.target_price(Decimal("5000"), 8, is_long=True) == Decimal("5002.00")
        assert tm.stop_price(Decimal("5000"), 8, is_long=False) == Decimal("5002.00")
        assert tm.target_price(Decimal("5000"), 8, is_long=False) == Decimal("4998.00")

    def test_risk_conversions(self):
        tm = TickMath(tick_size=Decimal("0.25"), tick_value=Decimal("1.25"))
        assert tm.risk_to_ticks(Decimal("25")) == 20
        assert tm.ticks_to_risk(20) == Decimal("25.00")

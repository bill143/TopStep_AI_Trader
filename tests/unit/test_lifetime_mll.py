# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G2 - Lifetime MLL guard
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for LifetimeMllGuard. 100% branch coverage target."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from risk.topstep_rules.lifetime_mll import LifetimeMllGuard


def _g(start="50000", mll="2500", clock=None):
    return LifetimeMllGuard(
        account_id="acct",
        starting_balance=Decimal(start),
        mll_amount=Decimal(mll),
        clock=clock or (lambda: datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)),
    )


class TestConstruction:
    def test_negative_start(self):
        with pytest.raises(ValueError):
            _g(start="-1")

    def test_zero_mll(self):
        with pytest.raises(ValueError):
            _g(mll="0")

    def test_mll_equal_start_rejected(self):
        with pytest.raises(ValueError):
            _g(start="5000", mll="5000")

    def test_mll_greater_than_start_rejected(self):
        with pytest.raises(ValueError):
            _g(start="5000", mll="6000")

    def test_empty_account_id(self):
        with pytest.raises(ValueError):
            LifetimeMllGuard(
                account_id="",
                starting_balance=Decimal("50000"),
                mll_amount=Decimal("2500"),
            )


class TestFloor:
    def test_floor_computed(self):
        g = _g()
        assert g.floor == Decimal("47500")


class TestEvaluate:
    def test_equity_must_be_decimal(self):
        g = _g()
        with pytest.raises(TypeError):
            g.evaluate(50000.0)  # type: ignore[arg-type]

    def test_not_breached_above_floor(self):
        g = _g()
        v = g.evaluate(Decimal("49000"))
        assert v.breached is False
        assert v.orders_blocked is False

    def test_breached_at_floor_exact(self):
        g = _g()
        v = g.evaluate(Decimal("47500"))
        assert v.breached is True
        assert v.orders_blocked is True

    def test_breached_below_floor(self):
        g = _g()
        v = g.evaluate(Decimal("40000"))
        assert v.breached is True

    def test_latches_on_subsequent_rebound(self):
        g = _g()
        g.evaluate(Decimal("47000"))  # breach
        v = g.evaluate(Decimal("50000"))  # rebound
        assert v.breached is True
        assert v.orders_blocked is True

    def test_breached_property(self):
        g = _g()
        assert g.breached is False
        g.evaluate(Decimal("40000"))
        assert g.breached is True


class TestReset:
    def test_manual_reset_clears_latch(self):
        g = _g()
        g.evaluate(Decimal("40000"))
        g.manual_reset()
        v = g.evaluate(Decimal("49000"))
        assert v.breached is False

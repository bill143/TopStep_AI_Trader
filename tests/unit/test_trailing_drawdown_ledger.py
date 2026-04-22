# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G1 - Trailing Drawdown ledger
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for Trailing Drawdown ledger. 100% branch coverage target."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from risk.topstep_rules.trailing_drawdown_ledger import (
    TddLock,
    TrailingDrawdownLedger,
)


@pytest.fixture
def clock():
    class Clock:
        def __init__(self):
            self.now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)

        def __call__(self):
            return self.now

        def tick(self, seconds: int = 1):
            from datetime import timedelta

            self.now = self.now + timedelta(seconds=seconds)

    return Clock()


def _ledger(clock, start="50000", tdd="2000", db=":memory:", acct="50k-combine-001"):
    return TrailingDrawdownLedger(
        account_id=acct,
        starting_balance=Decimal(start),
        tdd_amount=Decimal(tdd),
        db_path=db,
        clock=clock,
    )


class TestConstruction:
    def test_negative_starting_balance(self, clock):
        with pytest.raises(ValueError):
            _ledger(clock, start="-1")

    def test_zero_tdd(self, clock):
        with pytest.raises(ValueError):
            _ledger(clock, tdd="0")

    def test_empty_account_id(self, clock):
        with pytest.raises(ValueError):
            TrailingDrawdownLedger(
                account_id="",
                starting_balance=Decimal("50000"),
                tdd_amount=Decimal("2000"),
                clock=clock,
            )


class TestInitialState:
    def test_fresh_account_floor(self, clock):
        ledger = _ledger(clock)
        snap = ledger.snapshot()
        assert snap.peak_equity == Decimal("50000")
        assert snap.current_equity == Decimal("50000")
        assert snap.current_floor == Decimal("48000")
        assert snap.lock_state is TddLock.OPEN
        assert snap.breached is False

    def test_peak_equity_property(self, clock):
        ledger = _ledger(clock)
        assert ledger.peak_equity == Decimal("50000")

    def test_lock_state_property(self, clock):
        ledger = _ledger(clock)
        assert ledger.lock_state is TddLock.OPEN

    def test_current_floor_property(self, clock):
        ledger = _ledger(clock)
        assert ledger.current_floor == Decimal("48000")

    def test_event_count_starts_zero(self, clock):
        ledger = _ledger(clock)
        assert ledger.event_count() == 0


class TestTrailing:
    def test_floor_moves_up_with_peak(self, clock):
        ledger = _ledger(clock)
        ledger.update_equity(Decimal("50500"))
        assert ledger.current_floor == Decimal("48500")
        ledger.update_equity(Decimal("51000"))
        assert ledger.current_floor == Decimal("49000")

    def test_floor_does_not_move_down(self, clock):
        ledger = _ledger(clock)
        ledger.update_equity(Decimal("50500"))  # floor 48500
        ledger.update_equity(Decimal("50200"))  # peak stays 50500; floor 48500
        assert ledger.current_floor == Decimal("48500")

    def test_equity_must_be_decimal(self, clock):
        ledger = _ledger(clock)
        with pytest.raises(TypeError):
            ledger.update_equity(50000.0)  # type: ignore[arg-type]


class TestLockEngagement:
    def test_lock_engages_when_peak_crosses_start_plus_tdd(self, clock):
        ledger = _ledger(clock)
        ledger.update_equity(Decimal("51999"))
        assert ledger.lock_state is TddLock.OPEN
        ledger.update_equity(Decimal("52000"))
        assert ledger.lock_state is TddLock.LOCKED
        assert ledger.current_floor == Decimal("50000")

    def test_locked_floor_stays_at_start_even_when_equity_higher(self, clock):
        ledger = _ledger(clock)
        ledger.update_equity(Decimal("52500"))
        ledger.update_equity(Decimal("60000"))
        assert ledger.lock_state is TddLock.LOCKED
        assert ledger.current_floor == Decimal("50000")

    def test_lock_crossed_at_recorded(self, clock):
        ledger = _ledger(clock)
        ledger.update_equity(Decimal("52500"))
        snap = ledger.snapshot()
        assert snap.lock_crossed_at is not None


class TestBreach:
    def test_equity_at_floor_is_breach(self, clock):
        ledger = _ledger(clock)
        snap = ledger.update_equity(Decimal("48000"))
        assert snap.breached is True

    def test_equity_below_floor_is_breach(self, clock):
        ledger = _ledger(clock)
        snap = ledger.update_equity(Decimal("47900"))
        assert snap.breached is True

    def test_exact_start_with_no_movement_is_not_breach(self, clock):
        ledger = _ledger(clock)
        snap = ledger.update_equity(Decimal("50000"))
        assert snap.breached is False  # starting equity not treated as breach


class TestPersistence:
    def test_round_trip_through_sqlite(self, clock, tmp_path: Path):
        db = tmp_path / "tdd.sqlite"
        led1 = _ledger(clock, db=str(db))
        led1.update_equity(Decimal("52500"))  # triggers lock
        led1.close()

        led2 = _ledger(clock, db=str(db))
        assert led2.lock_state is TddLock.LOCKED
        assert led2.peak_equity == Decimal("52500")

    def test_rejects_constructor_mismatch_vs_db(self, clock, tmp_path: Path):
        db = tmp_path / "tdd.sqlite"
        led1 = _ledger(clock, db=str(db))
        led1.close()

        with pytest.raises(ValueError):
            TrailingDrawdownLedger(
                account_id="50k-combine-001",
                starting_balance=Decimal("150000"),  # different start!
                tdd_amount=Decimal("2000"),
                db_path=str(db),
                clock=clock,
            )

    def test_event_count_increments(self, clock):
        ledger = _ledger(clock)
        ledger.update_equity(Decimal("50100"))
        ledger.update_equity(Decimal("50200"))
        assert ledger.event_count() == 2

    def test_close_idempotent(self, clock):
        ledger = _ledger(clock)
        ledger.close()

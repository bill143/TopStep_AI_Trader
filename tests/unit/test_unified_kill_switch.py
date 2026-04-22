# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G6 - Unified kill-switch
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for UnifiedKillSwitch. 100% branch coverage target."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from risk.kill_switch.unified_kill_switch import (
    KillSwitchState,
    KillSwitchTrip,
    TripReason,
    UnifiedKillSwitch,
)

pytestmark = pytest.mark.asyncio


class FakeBroker:
    def __init__(self, cancel_count=3, flatten_count=2,
                 cancel_raises=False, flatten_raises=False):
        self.cancel_count = cancel_count
        self.flatten_count = flatten_count
        self.cancel_raises = cancel_raises
        self.flatten_raises = flatten_raises
        self.cancel_calls = 0
        self.flatten_calls = 0

    async def cancel_all_working_orders(self) -> int:
        self.cancel_calls += 1
        if self.cancel_raises:
            raise RuntimeError("broker down")
        return self.cancel_count

    async def flatten_all_positions(self) -> int:
        self.flatten_calls += 1
        if self.flatten_raises:
            raise RuntimeError("broker down")
        return self.flatten_count


class FakeMfa:
    def __init__(self, accept: set[str] | None = None):
        self._accept = accept or {"good-token"}

    def verify(self, authoriser: str, token: str) -> bool:
        return token in self._accept


def _switch(**over) -> UnifiedKillSwitch:
    defaults = dict(
        broker=FakeBroker(),
        mfa_verifier=FakeMfa(),
        daily_loss_limit=Decimal("500"),
        consecutive_loss_limit=3,
        flatten_on_trip=True,
        clock=lambda: datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc),
    )
    defaults.update(over)
    return UnifiedKillSwitch(**defaults)


class TestConstruction:
    async def test_zero_consecutive_rejected(self):
        with pytest.raises(ValueError):
            _switch(consecutive_loss_limit=0)

    async def test_zero_daily_loss_rejected(self):
        with pytest.raises(ValueError):
            _switch(daily_loss_limit=Decimal("0"))


class TestInitialState:
    async def test_armed_by_default(self):
        sw = _switch()
        assert sw.state is KillSwitchState.ARMED
        assert sw.orders_blocked is False
        assert sw.last_trip is None


class TestTrip:
    async def test_manual_trip_cancels_and_flattens(self):
        b = FakeBroker(cancel_count=5, flatten_count=3)
        sw = _switch(broker=b)
        trip = await sw.trip(TripReason.MANUAL, message="operator hit kill")
        assert sw.state is KillSwitchState.TRIPPED
        assert sw.orders_blocked
        assert trip.orders_cancelled == 5
        assert trip.positions_flattened == 3
        assert trip.reason is TripReason.MANUAL

    async def test_trip_without_flatten(self):
        b = FakeBroker()
        sw = _switch(broker=b, flatten_on_trip=False)
        trip = await sw.trip(TripReason.STALE_DATA)
        assert b.flatten_calls == 0
        assert trip.positions_flattened == 0

    async def test_second_trip_is_idempotent(self):
        b = FakeBroker()
        sw = _switch(broker=b)
        t1 = await sw.trip(TripReason.MANUAL)
        t2 = await sw.trip(TripReason.TDD_BREACH)
        assert t1 is t2
        assert b.cancel_calls == 1

    async def test_cancel_exception_swallowed(self):
        b = FakeBroker(cancel_raises=True)
        sw = _switch(broker=b)
        trip = await sw.trip(TripReason.BROKER_DISCONNECT)
        assert trip.orders_cancelled == 0  # error path sets zero
        assert sw.state is KillSwitchState.TRIPPED

    async def test_flatten_exception_swallowed(self):
        b = FakeBroker(flatten_raises=True)
        sw = _switch(broker=b)
        trip = await sw.trip(TripReason.TDD_BREACH)
        assert trip.positions_flattened == 0

    async def test_sink_receives_event(self):
        captured: list[KillSwitchTrip] = []
        sw = _switch(sink=captured.append)
        await sw.trip(TripReason.MANUAL)
        assert len(captured) == 1
        assert captured[0].reason is TripReason.MANUAL

    async def test_sink_exception_swallowed(self):
        def boom(_):
            raise RuntimeError("sink broke")

        sw = _switch(sink=boom)
        await sw.trip(TripReason.MANUAL)  # must not raise
        assert sw.state is KillSwitchState.TRIPPED

    async def test_trip_context_preserved(self):
        sw = _switch()
        trip = await sw.trip(
            TripReason.DAILY_LOSS_BREACH,
            message="lost $600",
            context={"daily_loss": "-600"},
        )
        assert trip.context == {"daily_loss": "-600"}


class TestTriggerFeeders:
    async def test_consecutive_losses_counter(self):
        sw = _switch()
        sw.record_trade_result(Decimal("-10"))
        sw.record_trade_result(Decimal("-5"))
        assert sw.consecutive_losses == 2
        assert sw.check_consecutive_losses() is False
        sw.record_trade_result(Decimal("-15"))
        assert sw.check_consecutive_losses() is True

    async def test_win_resets_streak(self):
        sw = _switch()
        sw.record_trade_result(Decimal("-10"))
        sw.record_trade_result(Decimal("-10"))
        sw.record_trade_result(Decimal("20"))
        assert sw.consecutive_losses == 0

    async def test_break_even_resets_streak(self):
        sw = _switch()
        sw.record_trade_result(Decimal("-10"))
        sw.record_trade_result(Decimal("0"))
        assert sw.consecutive_losses == 0

    async def test_daily_loss_trigger_true(self):
        sw = _switch(daily_loss_limit=Decimal("500"))
        assert sw.check_daily_loss(Decimal("-500")) is True
        assert sw.check_daily_loss(Decimal("-501")) is True

    async def test_daily_loss_trigger_false(self):
        sw = _switch(daily_loss_limit=Decimal("500"))
        assert sw.check_daily_loss(Decimal("-400")) is False

    async def test_daily_loss_trigger_unset_returns_false(self):
        sw = _switch(daily_loss_limit=None)
        assert sw.check_daily_loss(Decimal("-9999999")) is False


class TestReset:
    async def test_reset_rearms(self):
        sw = _switch()
        await sw.trip(TripReason.MANUAL)
        sw.reset("bill", "good-token")
        assert sw.state is KillSwitchState.ARMED
        assert sw.orders_blocked is False

    async def test_reset_clears_consecutive_counter(self):
        sw = _switch()
        sw.record_trade_result(Decimal("-10"))
        sw.record_trade_result(Decimal("-10"))
        await sw.trip(TripReason.MANUAL)
        sw.reset("bill", "good-token")
        assert sw.consecutive_losses == 0

    async def test_bad_mfa_rejected(self):
        sw = _switch()
        await sw.trip(TripReason.MANUAL)
        with pytest.raises(PermissionError):
            sw.reset("bill", "wrong-token")
        assert sw.state is KillSwitchState.TRIPPED

    async def test_empty_authoriser_rejected(self):
        sw = _switch()
        with pytest.raises(ValueError):
            sw.reset("", "good-token")

    async def test_empty_token_rejected(self):
        sw = _switch()
        with pytest.raises(ValueError):
            sw.reset("bill", "")

# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G7 - EOD flat worker
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for EodFlatWorker."""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from risk.compliance.eod_flat_worker import (
    EodFlatEvent,
    EodFlatWorker,
    SymbolCloseSchedule,
    load_close_schedule,
)

pytestmark = pytest.mark.asyncio


class FakeBroker:
    def __init__(self, cancel=2, flatten=1, cancel_raises=False, flatten_raises=False):
        self.cancel = cancel
        self.flatten = flatten
        self.cancel_raises = cancel_raises
        self.flatten_raises = flatten_raises
        self.calls: list[tuple[str, str]] = []

    async def cancel_all_working(self, symbol: str) -> int:
        self.calls.append(("cancel", symbol))
        if self.cancel_raises:
            raise RuntimeError("broker down")
        return self.cancel

    async def flatten_symbol(self, symbol: str) -> int:
        self.calls.append(("flatten", symbol))
        if self.flatten_raises:
            raise RuntimeError("broker down")
        return self.flatten


def _schedule(symbol="MES", close=time(20, 0), lead=5, weekdays=(0, 1, 2, 3, 4)):
    return SymbolCloseSchedule(
        symbol=symbol,
        close_time_utc=close,
        lead_minutes=lead,
        weekdays=weekdays,
    )


class TestValidation:
    async def test_lead_minutes_over_cap(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            SymbolCloseSchedule(
                symbol="MES", close_time_utc=time(20, 0), lead_minutes=999
            )


class TestNextFireTime:
    async def test_fire_today_before_window(self):
        # 2026-04-21 is a Tuesday (weekday 1).
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        w = EodFlatWorker(broker=FakeBroker(), schedules=[_schedule()], clock=lambda: now)
        target = w._next_fire_time(_schedule(), now)
        assert target == datetime(2026, 4, 21, 19, 55, tzinfo=timezone.utc)

    async def test_fire_tomorrow_after_today_window(self):
        # After today's fire time, next should be tomorrow.
        now = datetime(2026, 4, 21, 21, 0, tzinfo=timezone.utc)
        w = EodFlatWorker(broker=FakeBroker(), schedules=[_schedule()], clock=lambda: now)
        target = w._next_fire_time(_schedule(), now)
        assert target.date() == (now + timedelta(days=1)).date()

    async def test_weekend_skipped(self):
        # 2026-04-25 Sat -> expect skip to Monday.
        sat = datetime(2026, 4, 25, 21, 0, tzinfo=timezone.utc)
        w = EodFlatWorker(broker=FakeBroker(), schedules=[_schedule()], clock=lambda: sat)
        target = w._next_fire_time(_schedule(), sat)
        assert target.weekday() in (0, 1, 2, 3, 4)
        assert target > sat


class TestFireOnce:
    async def test_fires_inside_window(self):
        now = datetime(2026, 4, 21, 19, 57, tzinfo=timezone.utc)  # 3 min before close
        broker = FakeBroker(cancel=4, flatten=1)
        w = EodFlatWorker(broker=broker, schedules=[_schedule()], clock=lambda: now)
        events = await w.fire_once()
        assert len(events) == 1
        assert events[0].symbol == "MES"
        assert events[0].orders_cancelled == 4
        assert events[0].positions_flattened == 1

    async def test_no_fire_outside_window(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        w = EodFlatWorker(broker=FakeBroker(), schedules=[_schedule()], clock=lambda: now)
        assert await w.fire_once() == []

    async def test_no_fire_on_excluded_weekday(self):
        sat = datetime(2026, 4, 25, 19, 57, tzinfo=timezone.utc)
        w = EodFlatWorker(broker=FakeBroker(), schedules=[_schedule()], clock=lambda: sat)
        assert await w.fire_once() == []

    async def test_cancel_broker_error_handled(self):
        now = datetime(2026, 4, 21, 19, 57, tzinfo=timezone.utc)
        broker = FakeBroker(cancel_raises=True)
        w = EodFlatWorker(broker=broker, schedules=[_schedule()], clock=lambda: now)
        events = await w.fire_once()
        assert events[0].orders_cancelled == 0

    async def test_flatten_broker_error_handled(self):
        now = datetime(2026, 4, 21, 19, 57, tzinfo=timezone.utc)
        broker = FakeBroker(flatten_raises=True)
        w = EodFlatWorker(broker=broker, schedules=[_schedule()], clock=lambda: now)
        events = await w.fire_once()
        assert events[0].positions_flattened == 0

    async def test_sink_receives_event(self):
        now = datetime(2026, 4, 21, 19, 57, tzinfo=timezone.utc)
        captured: list[EodFlatEvent] = []
        w = EodFlatWorker(
            broker=FakeBroker(), schedules=[_schedule()], clock=lambda: now,
            sink=captured.append,
        )
        await w.fire_once()
        assert len(captured) == 1

    async def test_sink_exception_swallowed(self):
        now = datetime(2026, 4, 21, 19, 57, tzinfo=timezone.utc)

        def boom(_):
            raise RuntimeError("sink broke")

        w = EodFlatWorker(
            broker=FakeBroker(), schedules=[_schedule()], clock=lambda: now, sink=boom
        )
        events = await w.fire_once()
        assert len(events) == 1


class TestLifecycle:
    async def test_start_stop(self):
        # Use a schedule far in the future so the loop sleeps.
        now = datetime(2026, 4, 21, 1, 0, tzinfo=timezone.utc)
        w = EodFlatWorker(broker=FakeBroker(), schedules=[_schedule()], clock=lambda: now)
        await w.start()
        await asyncio.sleep(0.01)
        await w.stop()

    async def test_start_twice_raises(self):
        w = EodFlatWorker(broker=FakeBroker(), schedules=[_schedule()])
        await w.start()
        try:
            with pytest.raises(RuntimeError):
                await w.start()
        finally:
            await w.stop()

    async def test_empty_schedules_loop_exits(self):
        w = EodFlatWorker(broker=FakeBroker(), schedules=[])
        await w.start()
        # With no schedules the loop returns immediately.
        await asyncio.sleep(0.05)
        await w.stop()


class TestYamlLoader:
    async def test_real_yaml(self, project_root: Path):
        schedules = load_close_schedule(
            project_root / "config" / "schedules" / "session_close.yaml"
        )
        symbols = {s.symbol for s in schedules}
        assert {"MES", "MNQ", "MGC", "MCL"}.issubset(symbols)

    async def test_missing_yaml(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            load_close_schedule(tmp_path / "nope.yaml")

    async def test_empty_yaml(self, tmp_path: Path):
        p = tmp_path / "empty.yaml"
        p.write_text("")
        assert load_close_schedule(p) == ()

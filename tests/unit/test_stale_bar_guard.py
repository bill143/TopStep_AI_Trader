# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Stale-bar 3x guard (feature #3)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for the stale-bar guard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from data.feeds.stale_bar_guard import (
    Bar,
    StaleBarError,
    StaleBarGuard,
    StaleBarReport,
)


def _bar(ts: datetime, timeframe_minutes: int = 5, symbol: str = "MES") -> Bar:
    return Bar(
        symbol=symbol,
        timeframe_minutes=timeframe_minutes,
        timestamp=ts,
        open=Decimal("5000"),
        high=Decimal("5001"),
        low=Decimal("4999"),
        close=Decimal("5000.5"),
        volume=Decimal("1000"),
    )


class TestBarValidation:
    def test_naive_timestamp_rejected(self):
        with pytest.raises(ValueError):
            Bar(
                symbol="MES",
                timeframe_minutes=5,
                timestamp=datetime(2026, 4, 21, 12, 0),  # naive
                open=Decimal("5000"),
                high=Decimal("5001"),
                low=Decimal("4999"),
                close=Decimal("5000"),
            )

    def test_zero_timeframe_rejected(self):
        with pytest.raises(ValueError):
            Bar(
                symbol="MES",
                timeframe_minutes=0,
                timestamp=datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc),
                open=Decimal("5000"),
                high=Decimal("5001"),
                low=Decimal("4999"),
                close=Decimal("5000"),
            )


class TestGuardConstruction:
    def test_negative_multiplier_rejected(self):
        with pytest.raises(ValueError):
            StaleBarGuard(stale_multiplier=0)

    def test_bad_timestamp_side(self):
        with pytest.raises(ValueError):
            StaleBarGuard(bar_timestamp_side="middle")  # type: ignore[arg-type]


class TestFreshness:
    def test_fresh_bar_passes(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=5))  # bar just closed
        guard = StaleBarGuard(stale_multiplier=3, clock=lambda: now)
        r = guard.evaluate(bar)
        assert not r.is_stale
        assert r.age_minutes == pytest.approx(0.0, abs=0.01)

    def test_bar_age_measured_from_close(self):
        # Bar started 10 min ago on a 5-min TF, so it closed 5 min ago.
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=10), timeframe_minutes=5)
        guard = StaleBarGuard(clock=lambda: now)
        r = guard.evaluate(bar)
        assert r.age_minutes == pytest.approx(5.0, abs=0.01)
        assert r.stale_threshold_minutes == 15.0
        assert not r.is_stale

    def test_bar_at_exact_threshold_is_not_stale(self):
        # Exactly 3x TF after close -> threshold boundary, not past it.
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=5 + 15), timeframe_minutes=5)  # closed 15 min ago
        guard = StaleBarGuard(stale_multiplier=3, clock=lambda: now)
        r = guard.evaluate(bar)
        assert r.age_minutes == pytest.approx(15.0)
        assert not r.is_stale  # strict >

    def test_bar_just_past_threshold_is_stale(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(
            now - timedelta(minutes=5 + 15 + 1), timeframe_minutes=5
        )  # 16 min past close
        guard = StaleBarGuard(stale_multiplier=3, clock=lambda: now)
        r = guard.evaluate(bar)
        assert r.is_stale


class TestMultiplier:
    def test_1x_multiplier(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=10), timeframe_minutes=5)  # closed 5 min ago
        guard = StaleBarGuard(stale_multiplier=1, clock=lambda: now)
        r = guard.evaluate(bar)
        assert r.stale_threshold_minutes == 5
        assert not r.is_stale  # age == threshold

    def test_10x_multiplier_rescues_247_instrument_over_default(self):
        # A 5-min bar that closed 45 min ago is STALE under the 3x default
        # (threshold 15 min) but FRESH under 10x (threshold 50 min) - which
        # is why 24-7 instruments should opt into a higher multiplier.
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar_start = now - timedelta(minutes=50)  # close = now - 45 min
        default_guard = StaleBarGuard(stale_multiplier=3, clock=lambda: now)
        tolerant_guard = StaleBarGuard(stale_multiplier=10, clock=lambda: now)
        assert default_guard.evaluate(_bar(bar_start, timeframe_minutes=5)).is_stale
        assert not tolerant_guard.evaluate(_bar(bar_start, timeframe_minutes=5)).is_stale


class TestTimestampSide:
    def test_end_side(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=5), timeframe_minutes=5)  # ts = bar close time
        guard = StaleBarGuard(bar_timestamp_side="end", clock=lambda: now)
        r = guard.evaluate(bar)
        assert r.age_minutes == pytest.approx(5.0, abs=0.01)

    def test_end_vs_start_difference_equals_timeframe(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        ts = now - timedelta(minutes=30)

        g_start = StaleBarGuard(bar_timestamp_side="start", clock=lambda: now)
        g_end = StaleBarGuard(bar_timestamp_side="end", clock=lambda: now)
        r_start = g_start.evaluate(_bar(ts, timeframe_minutes=5))
        r_end = g_end.evaluate(_bar(ts, timeframe_minutes=5))
        assert r_end.age_minutes - r_start.age_minutes == pytest.approx(5.0, abs=0.01)


class TestRejectAndAlert:
    def test_reject_if_stale_raises(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(hours=10), timeframe_minutes=5)  # ancient
        guard = StaleBarGuard(clock=lambda: now)
        with pytest.raises(StaleBarError) as exc:
            guard.reject_if_stale(bar)
        assert "MES" in str(exc.value)
        assert exc.value.report.is_stale

    def test_reject_if_fresh_returns(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=5), timeframe_minutes=5)
        guard = StaleBarGuard(clock=lambda: now)
        guard.reject_if_stale(bar)  # no raise

    def test_is_fresh_shortcut(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(hours=10), timeframe_minutes=5)
        guard = StaleBarGuard(clock=lambda: now)
        assert not guard.is_fresh(bar)

    def test_alert_sink_called_on_stale(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(hours=10), timeframe_minutes=5)
        captured: list[StaleBarReport] = []
        guard = StaleBarGuard(clock=lambda: now, alert_sink=captured.append)
        guard.evaluate(bar)
        assert len(captured) == 1
        assert captured[0].symbol == "MES"

    def test_alert_sink_not_called_on_fresh(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=5), timeframe_minutes=5)
        captured: list[StaleBarReport] = []
        guard = StaleBarGuard(clock=lambda: now, alert_sink=captured.append)
        guard.evaluate(bar)
        assert captured == []

    def test_alert_sink_exception_swallowed(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(hours=10), timeframe_minutes=5)

        def boom(_: StaleBarReport):
            raise RuntimeError("alert broke")

        guard = StaleBarGuard(clock=lambda: now, alert_sink=boom)
        r = guard.evaluate(bar)  # must not raise
        assert r.is_stale

    def test_naive_clock_rejected(self):
        bar = _bar(datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc))
        guard = StaleBarGuard(clock=lambda: datetime(2026, 4, 21, 12, 0))
        with pytest.raises(ValueError):
            guard.evaluate(bar)


class TestReportAgeProperty:
    def test_age_timedelta(self):
        now = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = _bar(now - timedelta(minutes=10), timeframe_minutes=5)
        guard = StaleBarGuard(clock=lambda: now)
        r = guard.evaluate(bar)
        assert r.age == timedelta(minutes=5)

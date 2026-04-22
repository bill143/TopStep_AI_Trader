# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Yahoo bar cache + timeframe synthesis (feature #7)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for higher-timeframe bar synthesis."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from data.feeds.stale_bar_guard import Bar
from data.feeds.timeframe_synthesis import iter_synthesized, synthesize


def _one_min(ts: datetime, o: str, h: str, low: str, c: str, vol: str = "1") -> Bar:
    return Bar(
        symbol="MES",
        timeframe_minutes=1,
        timestamp=ts,
        open=Decimal(o),
        high=Decimal(h),
        low=Decimal(low),
        close=Decimal(c),
        volume=Decimal(vol),
    )


def _sequence(n: int, start: datetime) -> list[Bar]:
    return [_one_min(start + timedelta(minutes=i), "100", "101", "99", "100.5") for i in range(n)]


class TestBasic:
    def test_unsupported_tf_raises(self):
        with pytest.raises(ValueError):
            synthesize([], 7)

    def test_input_must_be_one_min(self):
        ts = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bar = Bar(
            symbol="MES",
            timeframe_minutes=5,
            timestamp=ts,
            open=Decimal("100"),
            high=Decimal("101"),
            low=Decimal("99"),
            close=Decimal("100"),
        )
        with pytest.raises(ValueError):
            synthesize([bar], 5)

    def test_empty_input_yields_empty(self):
        assert synthesize([], 5) == []


class TestRollup:
    def test_5_minute_bucket(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = [
            _one_min(start, "100", "110", "95", "105", "10"),
            _one_min(start + timedelta(minutes=1), "105", "112", "100", "108", "20"),
            _one_min(start + timedelta(minutes=2), "108", "109", "101", "103", "5"),
            _one_min(start + timedelta(minutes=3), "103", "107", "102", "106", "7"),
            _one_min(start + timedelta(minutes=4), "106", "108", "104", "107", "3"),
        ]
        result = synthesize(bars, 5)
        assert len(result) == 1
        bar5 = result[0]
        assert bar5.timestamp == start
        assert bar5.timeframe_minutes == 5
        assert bar5.open == Decimal("100")  # first bar's open
        assert bar5.high == Decimal("112")  # max high
        assert bar5.low == Decimal("95")  # min low
        assert bar5.close == Decimal("107")  # last bar's close
        assert bar5.volume == Decimal("45")

    def test_incomplete_bucket_dropped(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = _sequence(3, start)  # only 3 of 5 minutes present
        assert synthesize(bars, 5) == []

    def test_multiple_buckets(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = _sequence(10, start)
        result = synthesize(bars, 5)
        assert len(result) == 2
        assert result[0].timestamp == start
        assert result[1].timestamp == start + timedelta(minutes=5)

    def test_alignment_to_grid(self):
        # If input starts mid-bucket, that partial bucket is dropped.
        start = datetime(2026, 4, 21, 12, 3, tzinfo=timezone.utc)
        bars = _sequence(10, start)
        result = synthesize(bars, 5)
        # Only the complete 12:05-12:10 bucket (5 of 5) is synthesised.
        assert len(result) == 1
        assert result[0].timestamp == datetime(2026, 4, 21, 12, 5, tzinfo=timezone.utc)

    def test_15_minute_bucket(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = _sequence(15, start)
        result = synthesize(bars, 15)
        assert len(result) == 1
        assert result[0].timeframe_minutes == 15

    def test_hourly_bucket(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = _sequence(60, start)
        result = synthesize(bars, 60)
        assert len(result) == 1
        assert result[0].timeframe_minutes == 60
        assert result[0].volume == Decimal("60")

    def test_4hr_bucket(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = _sequence(240, start)
        result = synthesize(bars, 240)
        assert len(result) == 1

    def test_symbol_mismatch_raises(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = [
            _one_min(start, "100", "101", "99", "100"),
            Bar(
                symbol="MNQ",
                timeframe_minutes=1,
                timestamp=start + timedelta(minutes=1),
                open=Decimal("100"),
                high=Decimal("101"),
                low=Decimal("99"),
                close=Decimal("100"),
            ),
        ]
        with pytest.raises(ValueError):
            synthesize(bars, 5)


class TestIterator:
    def test_lazy_yields_same_result(self):
        start = datetime(2026, 4, 21, 12, 0, tzinfo=timezone.utc)
        bars = _sequence(10, start)
        lazy = list(iter_synthesized(bars, 5))
        eager = synthesize(bars, 5)
        assert lazy == eager

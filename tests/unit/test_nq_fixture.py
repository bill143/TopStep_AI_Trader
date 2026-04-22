# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 2 Phase 4 - synthetic NQ fixture + CSV feed
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for the synthetic NQ generator and CSV feed."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from data.feeds.csv_feed import CsvFeedConfig, iter_bars
from data.fixtures.nq_1m_sample import generate_nq_1m, write_nq_1m_csv


class TestNqFixture:
    def test_deterministic_with_seed(self):
        a = generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=10, seed=42)
        b = generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=10, seed=42)
        assert [(bar.open, bar.close) for bar in a] == [(bar.open, bar.close) for bar in b]

    def test_ticks_snapped(self):
        bars = generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=20)
        for b in bars:
            for price in (b.open, b.high, b.low, b.close):
                assert (price / Decimal("0.25")) == (price / Decimal("0.25")).quantize(Decimal("1"))

    def test_ohlc_invariants(self):
        bars = generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=50)
        for b in bars:
            assert b.high >= b.open and b.high >= b.close
            assert b.low <= b.open and b.low <= b.close

    def test_timestamps_monotonic(self):
        bars = generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=10)
        for earlier, later in zip(bars, bars[1:]):
            assert later.timestamp > earlier.timestamp

    def test_bad_start(self):
        with pytest.raises(ValueError):
            generate_nq_1m(datetime(2026, 4, 21, 13, 30), n_bars=10)  # naive

    def test_bad_n_bars(self):
        with pytest.raises(ValueError):
            generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=0)


class TestCsvRoundTrip:
    def test_write_and_read(self, tmp_path: Path):
        bars = generate_nq_1m(datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc), n_bars=20)
        csv_path = tmp_path / "nq.csv"
        write_nq_1m_csv(csv_path, bars)

        read = list(iter_bars(CsvFeedConfig(path=csv_path, symbol="NQ", timeframe_minutes=1)))
        assert len(read) == len(bars)
        for a, b in zip(bars, read):
            assert a.timestamp == b.timestamp
            assert a.open == b.open
            assert a.high == b.high
            assert a.low == b.low
            assert a.close == b.close

    def test_missing_csv_raises(self, tmp_path: Path):
        cfg = CsvFeedConfig(path=tmp_path / "nope.csv", symbol="NQ", timeframe_minutes=1)
        with pytest.raises(FileNotFoundError):
            list(iter_bars(cfg))

"""Tests for KronosFeatureEngineer — shape correctness, edge cases."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from app.services.ml.kronos.features import (
    KronosFeatureEngineer,
    MIN_CONTEXT_BARS,
    _parse_timeframe_minutes,
)


@pytest.fixture
def engineer():
    return KronosFeatureEngineer()


@pytest.fixture
def sample_bars():
    """Generate 100 OHLCV bar dicts."""
    base_time = datetime(2026, 4, 22, 10, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(100):
        price = 20000 + i * 5 + np.random.randn() * 2
        bars.append({
            "bar_time": (base_time + timedelta(minutes=15 * i)).isoformat(),
            "open": float(price),
            "high": float(price + 3),
            "low": float(price - 3),
            "close": float(price + 1),
            "volume": float(1000 + i),
        })
    return bars


class TestParseTimeframeMinutes:
    def test_minutes(self):
        assert _parse_timeframe_minutes("15m") == 15
        assert _parse_timeframe_minutes("1m") == 1

    def test_hours(self):
        assert _parse_timeframe_minutes("1h") == 60
        assert _parse_timeframe_minutes("4h") == 240

    def test_days(self):
        assert _parse_timeframe_minutes("1d") == 1440


class TestKronosFeatureEngineer:
    def test_prepare_returns_correct_shape(self, engineer, sample_bars):
        df, x_ts, y_ts, pred_len = engineer.prepare(sample_bars, "15m", "1h")
        assert len(df) == 100
        assert list(df.columns) == ["open", "high", "low", "close", "volume"]
        assert len(x_ts) == 100
        assert len(y_ts) == pred_len
        assert pred_len == 4  # 1h / 15m = 4 bars

    def test_prepare_pred_len_4h(self, engineer, sample_bars):
        _, _, y_ts, pred_len = engineer.prepare(sample_bars, "15m", "4h")
        assert pred_len == 16  # 4h / 15m = 16
        assert len(y_ts) == 16

    def test_prepare_too_few_bars_raises(self, engineer):
        bars = [
            {"open": 100, "high": 101, "low": 99, "close": 100, "volume": 10}
            for _ in range(10)
        ]
        with pytest.raises(ValueError, match="at least"):
            engineer.prepare(bars, "1m", "15m")

    def test_prepare_missing_columns_raises(self, engineer):
        bars = [{"price": 100}] * 50
        with pytest.raises(ValueError, match="Missing required"):
            engineer.prepare(bars, "1m", "15m")

    def test_prepare_from_dataframe(self, engineer):
        base = datetime(2026, 4, 22, 10, 0, tzinfo=timezone.utc)
        times = [base + timedelta(minutes=i) for i in range(50)]
        df = pd.DataFrame({
            "open": np.random.randn(50) + 100,
            "high": np.random.randn(50) + 101,
            "low": np.random.randn(50) + 99,
            "close": np.random.randn(50) + 100,
            "volume": np.abs(np.random.randn(50) * 100),
        }, index=pd.DatetimeIndex(times))
        result_df, x_ts, y_ts, pred_len = engineer.prepare(df, "1m", "15m")
        assert len(result_df) == 50
        assert pred_len == 15

    def test_prepare_fills_missing_volume(self, engineer):
        base = datetime(2026, 4, 22, 10, 0, tzinfo=timezone.utc)
        bars = [
            {
                "bar_time": (base + timedelta(minutes=i)).isoformat(),
                "open": 100, "high": 101, "low": 99, "close": 100,
            }
            for i in range(50)
        ]
        df, _, _, _ = engineer.prepare(bars, "1m", "15m")
        assert "volume" in df.columns
        assert (df["volume"] == 0.0).all()

    def test_y_timestamps_follow_x(self, engineer, sample_bars):
        _, x_ts, y_ts, _ = engineer.prepare(sample_bars, "15m", "1h")
        # First y timestamp should be 15m after last x timestamp.
        assert y_ts[0] == x_ts[-1] + timedelta(minutes=15)

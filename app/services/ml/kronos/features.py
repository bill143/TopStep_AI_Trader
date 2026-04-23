"""KronosFeatureEngineer — OHLCV bars → Kronos-compatible input tensors.

The Kronos model expects a DataFrame with columns [open, high, low, close,
volume] and DatetimeIndex-based timestamps for both historical (x) and
future (y) bars. This module handles the conversion from raw bar data
(dicts, lists, or DB records) into the format KronosPredictor.predict()
needs.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

# Minimum number of historical bars required for a meaningful forecast.
MIN_CONTEXT_BARS = 30
# Maximum bars to feed (Kronos max_context default is 512).
MAX_CONTEXT_BARS = 512


def _parse_timeframe_minutes(timeframe: str) -> int:
    """Convert '15m', '1h', '4h', '1d' etc. to minutes."""
    tf = timeframe.strip().lower()
    if tf.endswith("h"):
        return int(tf[:-1]) * 60
    if tf.endswith("d"):
        return int(tf[:-1]) * 1440
    return int(tf.rstrip("m"))


class KronosFeatureEngineer:
    """Converts raw OHLCV bars into Kronos-ready inputs.

    Usage::

        eng = KronosFeatureEngineer()
        df, x_ts, y_ts, pred_len = eng.prepare(bars, timeframe="15m", horizon="1h")
        prediction = await client.predict(df, x_ts, y_ts, pred_len, ...)
    """

    def prepare(
        self,
        bars: list[dict[str, Any]] | pd.DataFrame,
        timeframe: str = "15m",
        horizon: str = "1h",
    ) -> tuple[pd.DataFrame, pd.DatetimeIndex, pd.DatetimeIndex, int]:
        """Transform raw OHLCV bars into Kronos inputs.

        Args:
            bars: List of bar dicts with keys {bar_time, open, high, low,
                  close, volume} or a DataFrame with those columns.
            timeframe: Bar timeframe (e.g. '15m').
            horizon: Forecast horizon (e.g. '1h').

        Returns:
            (df, x_timestamps, y_timestamps, pred_len) tuple ready for
            KronosClient.predict().

        Raises:
            ValueError: If bars are insufficient or malformed.
        """
        df = self._to_dataframe(bars)
        self._validate(df)

        # Trim to MAX_CONTEXT_BARS
        if len(df) > MAX_CONTEXT_BARS:
            df = df.iloc[-MAX_CONTEXT_BARS:]

        tf_minutes = _parse_timeframe_minutes(timeframe)
        pred_len = self._compute_pred_len(timeframe, horizon)

        x_timestamps = pd.DatetimeIndex(df.index)
        y_timestamps = self._generate_future_timestamps(
            last_time=x_timestamps[-1],
            tf_minutes=tf_minutes,
            count=pred_len,
        )

        # Ensure we only pass the columns Kronos expects.
        kronos_df = df[["open", "high", "low", "close", "volume"]].copy()

        return kronos_df, x_timestamps, y_timestamps, pred_len

    def _to_dataframe(self, bars: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
        """Convert bar dicts to a DataFrame with DatetimeIndex."""
        if isinstance(bars, pd.DataFrame):
            df = bars.copy()
        else:
            df = pd.DataFrame(bars)

        required = {"open", "high", "low", "close"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"Missing required columns: {missing}")

        # Add volume if missing.
        if "volume" not in df.columns:
            df["volume"] = 0.0

        # Set index from bar_time if present.
        if "bar_time" in df.columns and not isinstance(df.index, pd.DatetimeIndex):
            df["bar_time"] = pd.to_datetime(df["bar_time"], utc=True)
            df = df.set_index("bar_time").sort_index()
        elif not isinstance(df.index, pd.DatetimeIndex):
            # Generate synthetic timestamps if none provided.
            df.index = pd.date_range(
                end=datetime.now(timezone.utc),
                periods=len(df),
                freq="min",
            )

        # Ensure numeric types.
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        return df

    def _validate(self, df: pd.DataFrame) -> None:
        """Validate the bar data meets minimum requirements."""
        if len(df) < MIN_CONTEXT_BARS:
            raise ValueError(
                f"Need at least {MIN_CONTEXT_BARS} bars, got {len(df)}"
            )

        if df[["open", "high", "low", "close"]].isnull().any().any():
            raise ValueError("OHLCV data contains NaN values in price columns")

        # Fill volume NaN with 0.
        df["volume"] = df["volume"].fillna(0.0)

    def _compute_pred_len(self, timeframe: str, horizon: str) -> int:
        """Compute the number of bars to predict for the given horizon."""
        tf_mins = _parse_timeframe_minutes(timeframe)
        h_mins = _parse_timeframe_minutes(horizon)
        return max(1, h_mins // tf_mins)

    def _generate_future_timestamps(
        self,
        last_time: pd.Timestamp,
        tf_minutes: int,
        count: int,
    ) -> pd.DatetimeIndex:
        """Generate future bar timestamps starting after the last historical bar."""
        delta = timedelta(minutes=tf_minutes)
        times = [last_time + delta * (i + 1) for i in range(count)]
        return pd.DatetimeIndex(times)

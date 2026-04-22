# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Yahoo bar cache + timeframe synthesis (feature #7)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Higher-timeframe synthesis from 1-minute OHLCV bars.

Synthesises 5m, 15m, 30m, 1h, 2h, 4h bars from an aligned stream of 1-min
bars. Alignment rule: the bucket for a bar whose open is at minute T is
``floor(T / tf_minutes) * tf_minutes`` - so a 15-min bucket starts on
:00, :15, :30, :45.

A higher-timeframe bar is emitted only when its bucket is **complete**
(count of 1-min bars == tf_minutes). Partial buckets are not emitted.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, Iterator

from data.feeds.stale_bar_guard import Bar

_ALLOWED_TFS: frozenset[int] = frozenset({5, 15, 30, 60, 120, 240})


def _bucket_start(ts: datetime, tf_minutes: int) -> datetime:
    """Return the UTC-aligned bucket start for ``ts`` on a ``tf_minutes`` grid."""
    if ts.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    base = datetime(ts.year, ts.month, ts.day, tzinfo=ts.tzinfo)
    minutes_since_midnight = int((ts - base).total_seconds() // 60)
    floored = (minutes_since_midnight // tf_minutes) * tf_minutes
    return base + timedelta(minutes=floored)


def synthesize(
    one_min_bars: Iterable[Bar], timeframe_minutes: int
) -> list[Bar]:
    """Synthesise higher-timeframe bars from a sequence of 1-minute bars.

    Parameters
    ----------
    one_min_bars:
        Iterable of ``Bar`` instances with ``timeframe_minutes == 1``.
        Bars must be in ascending timestamp order with no duplicates.
    timeframe_minutes:
        Target timeframe, one of 5, 15, 30, 60, 120, 240.

    Returns
    -------
    List of synthesised bars whose bucket is fully populated.
    """
    if timeframe_minutes not in _ALLOWED_TFS:
        raise ValueError(
            f"Unsupported timeframe {timeframe_minutes}; choose one of {sorted(_ALLOWED_TFS)}"
        )

    buckets: dict[datetime, list[Bar]] = {}
    symbol: str | None = None

    for bar in one_min_bars:
        if bar.timeframe_minutes != 1:
            raise ValueError(f"synthesis expects 1-min bars, got {bar.timeframe_minutes}")
        if symbol is None:
            symbol = bar.symbol
        elif bar.symbol != symbol:
            raise ValueError(f"symbol mismatch in input bars: {bar.symbol} vs {symbol}")
        bucket = _bucket_start(bar.timestamp, timeframe_minutes)
        buckets.setdefault(bucket, []).append(bar)

    out: list[Bar] = []
    for bucket_start in sorted(buckets):
        members = buckets[bucket_start]
        if len(members) != timeframe_minutes:
            # Incomplete bucket (gap in data or bucket still in-flight).
            continue
        out.append(_roll_up(members, bucket_start, timeframe_minutes))
    return out


def _roll_up(members: list[Bar], bucket_start: datetime, tf_minutes: int) -> Bar:
    members_sorted = sorted(members, key=lambda b: b.timestamp)
    high = max(b.high for b in members_sorted)
    low = min(b.low for b in members_sorted)
    volume = sum((b.volume for b in members_sorted), Decimal("0"))
    return Bar(
        symbol=members_sorted[0].symbol,
        timeframe_minutes=tf_minutes,
        timestamp=bucket_start,
        open=members_sorted[0].open,
        high=high,
        low=low,
        close=members_sorted[-1].close,
        volume=volume,
    )


def iter_synthesized(
    one_min_bars: Iterable[Bar], timeframe_minutes: int
) -> Iterator[Bar]:
    """Lazy variant of :func:`synthesize` - yields bars in chronological order."""
    yield from synthesize(one_min_bars, timeframe_minutes)

# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Stale-bar 3x guard (feature #3)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Stale-bar guard.

A bar-based engine must not compute entry signals from stale data. This
guard declares a bar **stale** when its age exceeds ``stale_multiplier``
times the strategy's native timeframe. The 3x default reflects three
compounding sources of lag:

  * bar timestamps typically mark the *start* of the period;
  * upstream data propagation can lag 1-5 minutes;
  * the engine's own poll jitter adds another 30-60s.

Multiplying by 3 keeps the guard tolerant of normal intraday hiccups
but absolutely catches market-closed gaps (where the next bar won't
arrive for hours).

The guard is pure - no I/O, no hidden state beyond what a caller hands
it - so it plugs directly into a strategy's entry path.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Callable, Literal

log = logging.getLogger(__name__)

BarSide = Literal["start", "end"]


@dataclass(frozen=True)
class Bar:
    """Minimal OHLCV bar. ``timestamp`` is UTC-aware."""

    symbol: str
    timeframe_minutes: int
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal = Decimal("0")

    def __post_init__(self):
        if self.timeframe_minutes <= 0:
            raise ValueError(f"timeframe_minutes must be > 0, got {self.timeframe_minutes}")
        if self.timestamp.tzinfo is None:
            raise ValueError("Bar.timestamp must be timezone-aware (UTC recommended)")


@dataclass(frozen=True)
class StaleBarReport:
    """Result of a single staleness check."""

    symbol: str
    bar_timestamp: datetime
    evaluated_at: datetime
    timeframe_minutes: int
    age_minutes: float
    stale_threshold_minutes: float
    is_stale: bool

    @property
    def age(self) -> timedelta:
        return timedelta(minutes=self.age_minutes)


class StaleBarGuard:
    """Rejects signals derived from bars older than ``stale_multiplier x timeframe``.

    Parameters
    ----------
    stale_multiplier:
        Tolerance in units of the bar's timeframe (default 3.0).
    bar_timestamp_side:
        ``"start"`` if bar timestamps are the *open* of the bar (CME/Yahoo convention),
        ``"end"`` if they are the close. Age is measured from the bar's close in either case.
    clock:
        Callable returning a UTC-aware ``datetime`` (injectable for tests).
    alert_sink:
        Optional callable invoked on every stale detection (e.g. telemetry, Slack).
    """

    DEFAULT_STALE_MULTIPLIER: float = 3.0

    def __init__(
        self,
        stale_multiplier: float = DEFAULT_STALE_MULTIPLIER,
        bar_timestamp_side: BarSide = "start",
        clock: Callable[[], datetime] | None = None,
        alert_sink: Callable[[StaleBarReport], None] | None = None,
    ) -> None:
        if stale_multiplier <= 0:
            raise ValueError(f"stale_multiplier must be > 0, got {stale_multiplier}")
        if bar_timestamp_side not in ("start", "end"):
            raise ValueError(f"bar_timestamp_side must be 'start' or 'end', got {bar_timestamp_side!r}")
        self._mult = float(stale_multiplier)
        self._side: BarSide = bar_timestamp_side
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._alert_sink = alert_sink

    def evaluate(self, bar: Bar) -> StaleBarReport:
        """Return a ``StaleBarReport`` describing the bar's staleness."""
        now = self._clock()
        if now.tzinfo is None:
            raise ValueError("clock() must return a timezone-aware datetime")
        bar_close = (
            bar.timestamp + timedelta(minutes=bar.timeframe_minutes)
            if self._side == "start"
            else bar.timestamp
        )
        age_minutes = (now - bar_close).total_seconds() / 60.0
        threshold = bar.timeframe_minutes * self._mult
        is_stale = age_minutes > threshold
        report = StaleBarReport(
            symbol=bar.symbol,
            bar_timestamp=bar.timestamp,
            evaluated_at=now,
            timeframe_minutes=bar.timeframe_minutes,
            age_minutes=age_minutes,
            stale_threshold_minutes=threshold,
            is_stale=is_stale,
        )
        if is_stale and self._alert_sink is not None:
            try:
                self._alert_sink(report)
            except Exception:
                log.exception("alert_sink raised for stale bar report %s", report)
        return report

    def reject_if_stale(self, bar: Bar) -> None:
        """Raise ``StaleBarError`` if the bar is stale; otherwise return silently."""
        report = self.evaluate(bar)
        if report.is_stale:
            raise StaleBarError(report)

    def is_fresh(self, bar: Bar) -> bool:
        """Shortcut returning ``True`` when the bar is within the freshness window."""
        return not self.evaluate(bar).is_stale


class StaleBarError(RuntimeError):
    """Raised by ``reject_if_stale`` when a bar exceeds the staleness threshold."""

    def __init__(self, report: StaleBarReport) -> None:
        super().__init__(
            f"Stale bar for {report.symbol}: age={report.age_minutes:.1f}min "
            f"threshold={report.stale_threshold_minutes:.1f}min "
            f"(timeframe={report.timeframe_minutes}min)"
        )
        self.report = report

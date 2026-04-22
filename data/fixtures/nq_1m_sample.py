# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 2 Phase 4 - deterministic synthetic bar generator
# Source repos NOT copied.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Synthetic NQ 1-minute OHLCV generator.

Used by the end-to-end backtest test. The generator is **deterministic**
(seeded) so every run produces identical bars. That means the backtest's
metrics are reproducible to the cent.

Shape
-----
* 5 trading hours = 300 bars (a compact but meaningful sample).
* Mean-reverting random walk around a drift - enough up/down motion to
  trigger both SL and TP in a simple momentum strategy.
* Tick grid enforced (0.25 for NQ/MNQ).
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from data.feeds.stale_bar_guard import Bar

NQ_TICK_SIZE = Decimal("0.25")


def _snap_to_tick(price: Decimal) -> Decimal:
    n_ticks = (price / NQ_TICK_SIZE).quantize(Decimal("1"))
    return n_ticks * NQ_TICK_SIZE


def generate_nq_1m(
    start_utc: datetime,
    n_bars: int = 300,
    open_price: Decimal = Decimal("20000.00"),
    seed: int = 42,
) -> list[Bar]:
    """Generate a sequence of synthetic 1-min NQ bars.

    Parameters
    ----------
    start_utc:
        Timezone-aware UTC datetime at which the first bar opens.
    n_bars:
        Number of bars to emit.
    open_price:
        Opening price of the first bar.
    seed:
        RNG seed - fixed for reproducibility.
    """
    if start_utc.tzinfo is None:
        raise ValueError("start_utc must be timezone-aware")
    if n_bars <= 0:
        raise ValueError("n_bars must be > 0")

    rng = random.Random(seed)
    bars: list[Bar] = []
    current_close = open_price

    for i in range(n_bars):
        bar_open = current_close
        # Drift + noise (in points; NQ tick is $5/pt)
        drift = Decimal(str(rng.gauss(0.0, 0.0)))  # deterministic zero-drift under seed
        noise = Decimal(str(rng.gauss(0.0, 3.0)))  # ~3 pts stddev
        close_raw = bar_open + drift + noise

        # High/low around open-close range with +/- 1-2 pts wick
        hi_wick = Decimal(str(abs(rng.gauss(0.0, 1.5))))
        lo_wick = Decimal(str(abs(rng.gauss(0.0, 1.5))))
        hi_raw = max(bar_open, close_raw) + hi_wick
        lo_raw = min(bar_open, close_raw) - lo_wick

        bar_open_s = _snap_to_tick(bar_open)
        bar_close = _snap_to_tick(close_raw)
        bar_high = _snap_to_tick(hi_raw)
        bar_low = _snap_to_tick(lo_raw)

        # Invariants: high >= open, close; low <= open, close
        bar_high = max(bar_high, bar_open_s, bar_close)
        bar_low = min(bar_low, bar_open_s, bar_close)

        volume = Decimal(rng.randint(200, 2000))

        bar = Bar(
            symbol="NQ",
            timeframe_minutes=1,
            timestamp=start_utc + timedelta(minutes=i),
            open=bar_open_s,
            high=bar_high,
            low=bar_low,
            close=bar_close,
            volume=volume,
        )
        bars.append(bar)
        current_close = bar_close

    return bars


def write_nq_1m_csv(path: Path, bars: list[Bar]) -> Path:
    """Write the fixture to a CSV usable by ``data.feeds.csv_feed``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for b in bars:
            writer.writerow([
                b.timestamp.isoformat(),
                str(b.open),
                str(b.high),
                str(b.low),
                str(b.close),
                str(b.volume),
            ])
    return path

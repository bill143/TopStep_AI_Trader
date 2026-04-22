# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §F - csv backtest feed
# Source repos NOT copied.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""CSV bar feed for backtests.

Expected columns (header required): ``timestamp, open, high, low, close, volume``.
Timestamps must be ISO-8601 with a timezone.

The feed materialises bars lazily; the engine iterates via ``iter_bars()``.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from data.feeds.stale_bar_guard import Bar


@dataclass(frozen=True)
class CsvFeedConfig:
    path: Path
    symbol: str
    timeframe_minutes: int


def iter_bars(config: CsvFeedConfig) -> Iterator[Bar]:
    """Yield bars from the CSV in file order."""
    if not config.path.is_file():
        raise FileNotFoundError(f"CSV feed not found: {config.path}")
    with config.path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            ts = datetime.fromisoformat(row["timestamp"])
            yield Bar(
                symbol=config.symbol,
                timeframe_minutes=config.timeframe_minutes,
                timestamp=ts,
                open=Decimal(row["open"]),
                high=Decimal(row["high"]),
                low=Decimal(row["low"]),
                close=Decimal(row["close"]),
                volume=Decimal(row.get("volume", "0")),
            )

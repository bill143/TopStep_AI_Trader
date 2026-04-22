# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Yahoo bar cache + timeframe synthesis (feature #7)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Local cache for Yahoo-style OHLCV bars.

Design notes
------------
* The cache key is ``(symbol, timeframe_minutes, start_iso, end_iso)``.
* Entries carry the fetch timestamp and a TTL. Fresh entries are served
  from memory; stale entries or cache misses call through to the
  injected ``BarFetcher``.
* Persistence is pluggable: an in-memory dict by default, and a tiny
  JSON-on-disk shim for dev/backtest reuse. Production can swap in Parquet
  via a ``BarFetcher`` wrapper without touching this module.

Explicit non-goals for Step 1: parquet writers, network-driven fetchers.
Those land in Step 2 once the tech stack is finalised.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Callable, Iterable, Protocol

from data.feeds.stale_bar_guard import Bar

log = logging.getLogger(__name__)


class CacheMiss(KeyError):
    """Raised when a cache lookup fails and no fetcher is configured."""


class BarFetcher(Protocol):
    """Callable signature used for cache-miss fallback.

    Implementations should be hermetic in tests - never hit the network.
    """

    def fetch_bars(
        self,
        symbol: str,
        timeframe_minutes: int,
        start_iso: str,
        end_iso: str,
    ) -> list[Bar]:
        ...


@dataclass
class YahooCacheEntry:
    """One cached window of bars with fetch metadata."""

    key: tuple[str, int, str, str]
    bars: tuple[Bar, ...]
    fetched_at: float  # monotonic seconds


class YahooBarCache:
    """TTL-cached bar store with optional fetcher fallback.

    Parameters
    ----------
    ttl_seconds:
        Entry freshness window.
    fetcher:
        Optional callable/Protocol used on cache miss or when the entry is stale.
    clock:
        Injectable monotonic clock.
    persist_path:
        Optional JSON file that is loaded on construction and written on each
        store. Absent or unreadable files are silently ignored (the cache still
        works in-memory).
    """

    DEFAULT_TTL: float = 24 * 60 * 60  # 24 hours - weekly-reuse freshness

    def __init__(
        self,
        ttl_seconds: float = DEFAULT_TTL,
        fetcher: BarFetcher | Callable[..., list[Bar]] | None = None,
        clock: Callable[[], float] = time.monotonic,
        persist_path: str | Path | None = None,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError(f"ttl_seconds must be > 0, got {ttl_seconds}")
        self._ttl = float(ttl_seconds)
        self._fetcher = fetcher
        self._clock = clock
        self._entries: dict[tuple[str, int, str, str], YahooCacheEntry] = {}
        self._lock = threading.RLock()
        self._persist_path = Path(persist_path) if persist_path else None
        if self._persist_path is not None and self._persist_path.is_file():
            self._load_from_disk()

    # --- persistence helpers ---------------------------------------
    def _load_from_disk(self) -> None:
        assert self._persist_path is not None
        try:
            raw = json.loads(self._persist_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.warning("could not load cache from %s; starting empty", self._persist_path)
            return
        for rec in raw.get("entries", []):
            key = tuple(rec["key"])  # type: ignore[assignment]
            bars = tuple(
                Bar(
                    symbol=b["symbol"],
                    timeframe_minutes=b["timeframe_minutes"],
                    timestamp=_parse_iso(b["timestamp"]),
                    open=Decimal(b["open"]),
                    high=Decimal(b["high"]),
                    low=Decimal(b["low"]),
                    close=Decimal(b["close"]),
                    volume=Decimal(b.get("volume", "0")),
                )
                for b in rec["bars"]
            )
            self._entries[key] = YahooCacheEntry(
                key=key, bars=bars, fetched_at=rec.get("fetched_at", 0.0)
            )

    def _write_to_disk(self) -> None:
        if self._persist_path is None:
            return
        payload = {
            "entries": [
                {
                    "key": list(e.key),
                    "fetched_at": e.fetched_at,
                    "bars": [
                        {
                            "symbol": b.symbol,
                            "timeframe_minutes": b.timeframe_minutes,
                            "timestamp": b.timestamp.isoformat(),
                            "open": str(b.open),
                            "high": str(b.high),
                            "low": str(b.low),
                            "close": str(b.close),
                            "volume": str(b.volume),
                        }
                        for b in e.bars
                    ],
                }
                for e in self._entries.values()
            ]
        }
        tmp = self._persist_path.with_suffix(self._persist_path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(self._persist_path)

    # --- core ops ---------------------------------------------------
    def _is_fresh(self, entry: YahooCacheEntry) -> bool:
        return (self._clock() - entry.fetched_at) < self._ttl

    def _key(self, symbol: str, tf: int, start_iso: str, end_iso: str) -> tuple[str, int, str, str]:
        return (symbol, int(tf), start_iso, end_iso)

    def store(
        self,
        symbol: str,
        timeframe_minutes: int,
        start_iso: str,
        end_iso: str,
        bars: Iterable[Bar],
    ) -> None:
        key = self._key(symbol, timeframe_minutes, start_iso, end_iso)
        with self._lock:
            self._entries[key] = YahooCacheEntry(
                key=key, bars=tuple(bars), fetched_at=self._clock()
            )
            self._write_to_disk()

    def get(
        self,
        symbol: str,
        timeframe_minutes: int,
        start_iso: str,
        end_iso: str,
        force_refresh: bool = False,
    ) -> list[Bar]:
        """Return a list of bars for the window.

        Cache flow: fresh hit -> cached bars. Miss or stale -> fetcher.
        No fetcher + no cached copy -> ``CacheMiss``.
        """
        key = self._key(symbol, timeframe_minutes, start_iso, end_iso)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and not force_refresh and self._is_fresh(entry):
                return list(entry.bars)

        if self._fetcher is None:
            if entry is not None:
                return list(entry.bars)  # stale-but-present
            raise CacheMiss(key)

        fn = (
            self._fetcher.fetch_bars
            if hasattr(self._fetcher, "fetch_bars")
            else self._fetcher
        )
        fresh_bars = fn(symbol, timeframe_minutes, start_iso, end_iso)
        self.store(symbol, timeframe_minutes, start_iso, end_iso, fresh_bars)
        return list(fresh_bars)

    def invalidate(self, symbol: str | None = None) -> None:
        """Drop cached entries (all, or scoped to one symbol)."""
        with self._lock:
            if symbol is None:
                self._entries.clear()
            else:
                drop = [k for k in self._entries if k[0] == symbol]
                for k in drop:
                    self._entries.pop(k, None)
            self._write_to_disk()

    def size(self) -> int:
        with self._lock:
            return len(self._entries)


def _parse_iso(s: str):
    from datetime import datetime

    return datetime.fromisoformat(s)

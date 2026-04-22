# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Yahoo bar cache + timeframe synthesis (feature #7)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for YahooBarCache - all hermetic, zero network calls."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from data.cache.yahoo_bar_cache import CacheMiss, YahooBarCache
from data.feeds.stale_bar_guard import Bar


def _bar(i: int = 0, symbol: str = "MES") -> Bar:
    return Bar(
        symbol=symbol,
        timeframe_minutes=1,
        timestamp=datetime(2026, 4, 21, 12, i, tzinfo=timezone.utc),
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
        volume=Decimal("10"),
    )


class FakeClock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class ScriptedFetcher:
    def __init__(self, responses: list[list[Bar]]):
        self._queue = list(responses)
        self.calls: list[tuple] = []

    def fetch_bars(self, symbol, tf, start, end):
        self.calls.append((symbol, tf, start, end))
        if not self._queue:
            raise RuntimeError("out of scripted responses")
        return self._queue.pop(0)


class TestBasic:
    def test_constructor_rejects_zero_ttl(self):
        with pytest.raises(ValueError):
            YahooBarCache(ttl_seconds=0)

    def test_store_and_retrieve(self):
        c = YahooBarCache()
        c.store("MES", 1, "2026-04-21T12:00Z", "2026-04-21T12:10Z", [_bar(0), _bar(1)])
        result = c.get("MES", 1, "2026-04-21T12:00Z", "2026-04-21T12:10Z")
        assert len(result) == 2
        assert result[0].timestamp == _bar(0).timestamp

    def test_miss_no_fetcher_raises(self):
        c = YahooBarCache()
        with pytest.raises(CacheMiss):
            c.get("MES", 1, "a", "b")

    def test_size_and_invalidate(self):
        c = YahooBarCache()
        c.store("MES", 1, "a", "b", [_bar()])
        c.store("MNQ", 1, "a", "b", [_bar(symbol="MNQ")])
        assert c.size() == 2
        c.invalidate("MES")
        assert c.size() == 1
        c.invalidate()
        assert c.size() == 0


class TestFetcherFallback:
    def test_miss_calls_fetcher(self):
        fetcher = ScriptedFetcher([[_bar(), _bar(1)]])
        c = YahooBarCache(fetcher=fetcher)
        result = c.get("MES", 1, "a", "b")
        assert len(result) == 2
        assert fetcher.calls == [("MES", 1, "a", "b")]

    def test_hit_does_not_call_fetcher(self):
        fetcher = ScriptedFetcher([[_bar()], [_bar()]])
        c = YahooBarCache(fetcher=fetcher)
        c.get("MES", 1, "a", "b")
        c.get("MES", 1, "a", "b")
        assert len(fetcher.calls) == 1  # second call served from cache

    def test_stale_triggers_fetch(self):
        clock = FakeClock()
        fetcher = ScriptedFetcher([[_bar()], [_bar(1), _bar(2)]])
        c = YahooBarCache(ttl_seconds=60, fetcher=fetcher, clock=clock)

        c.get("MES", 1, "a", "b")
        clock.advance(61)
        result = c.get("MES", 1, "a", "b")
        assert len(result) == 2
        assert len(fetcher.calls) == 2

    def test_force_refresh_bypasses_cache(self):
        fetcher = ScriptedFetcher([[_bar()], [_bar(1), _bar(2)]])
        c = YahooBarCache(fetcher=fetcher)
        c.get("MES", 1, "a", "b")
        result = c.get("MES", 1, "a", "b", force_refresh=True)
        assert len(result) == 2

    def test_plain_callable_fetcher(self):
        calls = []

        def f(symbol, tf, start, end):
            calls.append((symbol, tf, start, end))
            return [_bar()]

        c = YahooBarCache(fetcher=f)
        result = c.get("MES", 1, "a", "b")
        assert len(result) == 1
        assert calls == [("MES", 1, "a", "b")]

    def test_stale_but_present_used_when_no_fetcher(self):
        clock = FakeClock()
        c = YahooBarCache(ttl_seconds=60, clock=clock)
        c.store("MES", 1, "a", "b", [_bar()])
        clock.advance(9999)
        # No fetcher; stale entry is better than exception.
        result = c.get("MES", 1, "a", "b")
        assert len(result) == 1


class TestPersistence:
    def test_round_trip(self, tmp_path: Path):
        path = tmp_path / "cache.json"
        c1 = YahooBarCache(persist_path=path)
        c1.store("MES", 1, "2026-04-21T12:00Z", "2026-04-21T12:05Z", [_bar(0), _bar(1)])
        assert path.is_file()

        c2 = YahooBarCache(persist_path=path)
        # Stale will be returned because clock reset, but no fetcher -> stale-but-present.
        bars = c2.get("MES", 1, "2026-04-21T12:00Z", "2026-04-21T12:05Z")
        assert len(bars) == 2
        assert bars[0].close == Decimal("100")

    def test_corrupt_persist_file_is_ignored(self, tmp_path: Path):
        path = tmp_path / "cache.json"
        path.write_text("{not-json}")
        c = YahooBarCache(persist_path=path)  # must not raise
        assert c.size() == 0

    def test_missing_persist_file_ok(self, tmp_path: Path):
        path = tmp_path / "nope.json"
        c = YahooBarCache(persist_path=path)
        assert c.size() == 0

    def test_invalidate_persists(self, tmp_path: Path):
        path = tmp_path / "cache.json"
        c = YahooBarCache(persist_path=path)
        c.store("MES", 1, "a", "b", [_bar()])
        c.store("MNQ", 1, "a", "b", [_bar(symbol="MNQ")])
        c.invalidate("MES")

        c2 = YahooBarCache(persist_path=path)
        assert c2.size() == 1

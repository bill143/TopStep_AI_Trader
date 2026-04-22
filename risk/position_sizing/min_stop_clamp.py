# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: API-driven min-stop clamp with TTL cache (feature #1)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Minimum-stop-distance clamp with TTL cache.

Futures brokers reject stop orders closer than a per-symbol minimum. The
actual number is not published statically - we query the broker at most once
per TTL window and cache the answer. On cache miss, expiry, or an explicit
refresh hint, we refetch.

The clamp is deliberately monotonic-upward: given a requested stop distance
in ticks, it returns ``max(requested, minimum)`` - we never lower a caller's
stop. A local fallback table is consulted when the broker provider is
unreachable; the fallback is almost always conservative (wider than the
broker minimum) because the alternative is an order rejection mid-trade.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Protocol


class BrokerMinStopProvider(Protocol):
    """Protocol the clamp uses to query live broker minimums.

    Implementations are typically an HTTP client wrapper. The protocol
    is sync for clamp-time simplicity; async variants can wrap a
    ``run_coroutine_threadsafe`` shim.
    """

    def fetch_min_stop_ticks(self, symbol: str) -> Decimal:
        """Return the current minimum stop distance in ticks for ``symbol``.

        Implementations should raise on failure - the clamp catches and falls
        back to the local default rather than silently accepting zero.
        """
        ...


@dataclass(frozen=True)
class MinStopRecord:
    """One cached min-stop reading with its fetch timestamp."""

    symbol: str
    min_stop_ticks: Decimal
    fetched_at: float  # monotonic seconds


class MinStopClamp:
    """Thread-safe TTL-cached min-stop clamp.

    Parameters
    ----------
    provider:
        Callable that takes a symbol and returns its current minimum stop
        distance in ticks. Typically a ``BrokerMinStopProvider`` instance.
    fallback_ticks:
        Per-symbol defaults used when ``provider`` raises. Consulted only on
        provider failure - on success the broker value wins, even if wider.
    ttl_seconds:
        How long a cached reading is trusted. Defaults to 900s (15 min) to
        balance API load against drift.
    clock:
        Injectable clock for deterministic tests (returns monotonic seconds).
    """

    DEFAULT_TTL_SECONDS: float = 900.0

    def __init__(
        self,
        provider: BrokerMinStopProvider | Callable[[str], Decimal] | None = None,
        fallback_ticks: dict[str, Decimal] | None = None,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError(f"ttl_seconds must be > 0, got {ttl_seconds}")
        self._provider = provider
        self._fallback = dict(fallback_ticks or {})
        self._ttl = float(ttl_seconds)
        self._clock = clock
        self._cache: dict[str, MinStopRecord] = {}
        self._lock = threading.RLock()

    # --- cache management -----------------------------------------------
    def _is_fresh(self, rec: MinStopRecord) -> bool:
        return (self._clock() - rec.fetched_at) < self._ttl

    def _call_provider(self, symbol: str) -> Decimal | None:
        if self._provider is None:
            return None
        try:
            fn = (
                self._provider.fetch_min_stop_ticks
                if hasattr(self._provider, "fetch_min_stop_ticks")
                else self._provider
            )
            value = fn(symbol)
        except Exception:
            return None
        # Defensive: broker must not return zero/negative.
        if not isinstance(value, Decimal):
            try:
                value = Decimal(str(value))
            except Exception:
                return None
        if value <= Decimal("0"):
            return None
        return value

    def invalidate(self, symbol: str | None = None) -> None:
        """Drop cached entry for ``symbol`` (or all entries if ``None``)."""
        with self._lock:
            if symbol is None:
                self._cache.clear()
            else:
                self._cache.pop(symbol, None)

    def get_min_stop_ticks(self, symbol: str, force_refresh: bool = False) -> Decimal:
        """Return the current min-stop distance in ticks for ``symbol``.

        Cache flow:
          1. If a fresh cached reading exists and ``force_refresh`` is False, use it.
          2. Else call the provider; on success, cache and return.
          3. On provider failure, use ``fallback_ticks[symbol]`` if present.
          4. Else raise ``KeyError`` (no broker, no fallback - caller's problem).
        """
        with self._lock:
            cached = self._cache.get(symbol)
            if cached is not None and not force_refresh and self._is_fresh(cached):
                return cached.min_stop_ticks

            fresh = self._call_provider(symbol)
            if fresh is not None:
                self._cache[symbol] = MinStopRecord(symbol, fresh, self._clock())
                return fresh

            if symbol in self._fallback:
                return self._fallback[symbol]

            if cached is not None:
                # Stale cache is better than exception when broker is down.
                return cached.min_stop_ticks

            raise KeyError(
                f"No min-stop data for {symbol!r}: provider failed and no fallback configured."
            )

    def clamp_ticks(
        self,
        symbol: str,
        requested_ticks: Decimal | int,
        force_refresh: bool = False,
    ) -> Decimal:
        """Return ``max(requested_ticks, min_stop_ticks(symbol))``.

        Never returns a distance tighter than the broker minimum. Requested
        distances less than 1 tick are clamped to the minimum; 0 or negative
        are rejected (a negative stop is a bug, not a clamp case).
        """
        req = requested_ticks if isinstance(requested_ticks, Decimal) else Decimal(requested_ticks)
        if req <= Decimal("0"):
            raise ValueError(f"requested_ticks must be > 0, got {req}")
        floor = self.get_min_stop_ticks(symbol, force_refresh=force_refresh)
        return req if req >= floor else floor

    # --- diagnostics -----------------------------------------------------
    def snapshot(self) -> tuple[MinStopRecord, ...]:
        """Return a point-in-time copy of the cache (for telemetry/tests)."""
        with self._lock:
            return tuple(self._cache.values())

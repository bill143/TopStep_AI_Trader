# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: API-driven min-stop clamp with TTL cache (feature #1)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for MinStopClamp."""

from __future__ import annotations

from decimal import Decimal

import pytest

from risk.position_sizing.min_stop_clamp import MinStopClamp


class FakeClock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class ScriptedProvider:
    """Returns pre-scripted responses; records calls."""

    def __init__(self, responses_by_symbol: dict[str, list[Decimal | Exception]]):
        self._responses = {k: list(v) for k, v in responses_by_symbol.items()}
        self.calls: list[str] = []

    def fetch_min_stop_ticks(self, symbol: str) -> Decimal:
        self.calls.append(symbol)
        if symbol not in self._responses or not self._responses[symbol]:
            raise KeyError(symbol)
        nxt = self._responses[symbol].pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


class TestConstruction:
    def test_default_ttl(self):
        c = MinStopClamp()
        assert c._ttl == MinStopClamp.DEFAULT_TTL_SECONDS

    def test_ttl_must_be_positive(self):
        with pytest.raises(ValueError):
            MinStopClamp(ttl_seconds=0)

    def test_negative_ttl(self):
        with pytest.raises(ValueError):
            MinStopClamp(ttl_seconds=-1)


class TestCacheFlow:
    def test_hit_uses_cache(self):
        clock = FakeClock()
        prov = ScriptedProvider({"MES": [Decimal("4")]})
        c = MinStopClamp(provider=prov, ttl_seconds=60, clock=clock)

        assert c.get_min_stop_ticks("MES") == Decimal("4")
        assert c.get_min_stop_ticks("MES") == Decimal("4")
        assert prov.calls == ["MES"]  # only one call

    def test_expires_after_ttl(self):
        clock = FakeClock()
        prov = ScriptedProvider({"MES": [Decimal("4"), Decimal("5")]})
        c = MinStopClamp(provider=prov, ttl_seconds=60, clock=clock)

        assert c.get_min_stop_ticks("MES") == Decimal("4")
        clock.advance(61)
        assert c.get_min_stop_ticks("MES") == Decimal("5")
        assert len(prov.calls) == 2

    def test_force_refresh_bypasses_cache(self):
        clock = FakeClock()
        prov = ScriptedProvider({"MES": [Decimal("4"), Decimal("6")]})
        c = MinStopClamp(provider=prov, ttl_seconds=9999, clock=clock)

        assert c.get_min_stop_ticks("MES") == Decimal("4")
        assert c.get_min_stop_ticks("MES", force_refresh=True) == Decimal("6")

    def test_invalidate_symbol(self):
        clock = FakeClock()
        prov = ScriptedProvider({"MES": [Decimal("4"), Decimal("7")]})
        c = MinStopClamp(provider=prov, ttl_seconds=9999, clock=clock)

        c.get_min_stop_ticks("MES")
        c.invalidate("MES")
        assert c.get_min_stop_ticks("MES") == Decimal("7")

    def test_invalidate_all(self):
        clock = FakeClock()
        prov = ScriptedProvider({
            "MES": [Decimal("4"), Decimal("9")],
            "MNQ": [Decimal("5"), Decimal("10")],
        })
        c = MinStopClamp(provider=prov, ttl_seconds=9999, clock=clock)

        c.get_min_stop_ticks("MES")
        c.get_min_stop_ticks("MNQ")
        c.invalidate()
        assert c.get_min_stop_ticks("MES") == Decimal("9")
        assert c.get_min_stop_ticks("MNQ") == Decimal("10")


class TestFallback:
    def test_fallback_used_on_provider_failure(self):
        prov = ScriptedProvider({"MES": [RuntimeError("boom")]})
        c = MinStopClamp(
            provider=prov,
            fallback_ticks={"MES": Decimal("8")},
        )
        assert c.get_min_stop_ticks("MES") == Decimal("8")

    def test_fallback_ignored_when_provider_works(self):
        prov = ScriptedProvider({"MES": [Decimal("3")]})
        c = MinStopClamp(
            provider=prov,
            fallback_ticks={"MES": Decimal("99")},
        )
        assert c.get_min_stop_ticks("MES") == Decimal("3")

    def test_no_provider_no_fallback_raises(self):
        c = MinStopClamp()
        with pytest.raises(KeyError):
            c.get_min_stop_ticks("MES")

    def test_stale_cache_used_when_broker_dies_and_no_fallback(self):
        clock = FakeClock()
        prov = ScriptedProvider({"MES": [Decimal("4"), RuntimeError("down")]})
        c = MinStopClamp(provider=prov, ttl_seconds=60, clock=clock)

        c.get_min_stop_ticks("MES")  # cache populated with 4
        clock.advance(9999)  # force expiry
        # Provider raises; no fallback; stale cache beats exception.
        assert c.get_min_stop_ticks("MES") == Decimal("4")

    def test_provider_returns_zero_is_rejected(self):
        prov = ScriptedProvider({"MES": [Decimal("0")]})
        c = MinStopClamp(
            provider=prov, fallback_ticks={"MES": Decimal("8")}
        )
        assert c.get_min_stop_ticks("MES") == Decimal("8")

    def test_provider_returns_negative_rejected(self):
        prov = ScriptedProvider({"MES": [Decimal("-3")]})
        c = MinStopClamp(
            provider=prov, fallback_ticks={"MES": Decimal("8")}
        )
        assert c.get_min_stop_ticks("MES") == Decimal("8")

    def test_provider_callable_not_protocol(self):
        calls = []

        def callable_provider(symbol: str) -> Decimal:
            calls.append(symbol)
            return Decimal("7")

        c = MinStopClamp(provider=callable_provider)
        assert c.get_min_stop_ticks("MES") == Decimal("7")
        assert calls == ["MES"]

    def test_provider_non_decimal_return_coerced(self):
        def stringy(symbol: str) -> Decimal:
            return "5"  # type: ignore[return-value]

        c = MinStopClamp(provider=stringy)
        assert c.get_min_stop_ticks("MES") == Decimal("5")

    def test_provider_unparseable_return_fallback(self):
        def garbage(symbol: str) -> Decimal:
            return object()  # type: ignore[return-value]

        c = MinStopClamp(provider=garbage, fallback_ticks={"MES": Decimal("9")})
        assert c.get_min_stop_ticks("MES") == Decimal("9")


class TestClamp:
    def test_requested_above_floor_passes(self):
        c = MinStopClamp(fallback_ticks={"MES": Decimal("4")})
        assert c.clamp_ticks("MES", 10) == Decimal("10")

    def test_requested_below_floor_clamped(self):
        c = MinStopClamp(fallback_ticks={"MES": Decimal("4")})
        assert c.clamp_ticks("MES", 2) == Decimal("4")

    def test_requested_equals_floor(self):
        c = MinStopClamp(fallback_ticks={"MES": Decimal("4")})
        assert c.clamp_ticks("MES", 4) == Decimal("4")

    def test_zero_request_rejected(self):
        c = MinStopClamp(fallback_ticks={"MES": Decimal("4")})
        with pytest.raises(ValueError):
            c.clamp_ticks("MES", 0)

    def test_negative_request_rejected(self):
        c = MinStopClamp(fallback_ticks={"MES": Decimal("4")})
        with pytest.raises(ValueError):
            c.clamp_ticks("MES", -1)

    def test_decimal_request(self):
        c = MinStopClamp(fallback_ticks={"MES": Decimal("4")})
        assert c.clamp_ticks("MES", Decimal("4.5")) == Decimal("4.5")


class TestSnapshot:
    def test_snapshot_reflects_cache(self):
        clock = FakeClock()
        prov = ScriptedProvider({"MES": [Decimal("4")], "MNQ": [Decimal("5")]})
        c = MinStopClamp(provider=prov, clock=clock)

        c.get_min_stop_ticks("MES")
        c.get_min_stop_ticks("MNQ")
        snap = c.snapshot()
        syms = {r.symbol for r in snap}
        assert syms == {"MES", "MNQ"}
        assert all(r.fetched_at == 1000.0 for r in snap)

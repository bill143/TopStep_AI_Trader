# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Proactive JWT refresh worker (feature #8)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for the JWT refresh worker.

All tests are hermetic: no network, no real clock. We exercise the state
machine via scripted async refreshers and short timings.
"""

from __future__ import annotations

import asyncio

import pytest

from execution.topstepx.jwt_refresh_worker import (
    AuthState,
    JwtRefreshWorker,
    JwtToken,
)

pytestmark = pytest.mark.asyncio


class ScriptedRefresher:
    def __init__(self, responses: list):
        self._queue = list(responses)
        self.calls = 0

    async def refresh(self) -> JwtToken:
        self.calls += 1
        if not self._queue:
            raise RuntimeError("out of scripted responses")
        r = self._queue.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _tok(value: str, issued: float, ttl: float) -> JwtToken:
    return JwtToken(value=value, issued_at=issued, expires_at=issued + ttl)


class TestConstruction:
    async def test_bad_safety_ratio(self):
        with pytest.raises(ValueError):
            JwtRefreshWorker(refresher=ScriptedRefresher([]), safety_ratio=0)

    async def test_bad_safety_ratio_over_one(self):
        with pytest.raises(ValueError):
            JwtRefreshWorker(refresher=ScriptedRefresher([]), safety_ratio=1)

    async def test_bad_base_backoff(self):
        with pytest.raises(ValueError):
            JwtRefreshWorker(refresher=ScriptedRefresher([]), base_backoff=0)

    async def test_cap_below_base_rejected(self):
        with pytest.raises(ValueError):
            JwtRefreshWorker(
                refresher=ScriptedRefresher([]),
                base_backoff=5,
                max_backoff=1,
            )


class TestInitialRefresh:
    async def test_start_refreshes_immediately(self):
        r = ScriptedRefresher([_tok("abc", issued=100.0, ttl=3600.0)])
        clock_val = [100.0]
        w = JwtRefreshWorker(refresher=r, clock=lambda: clock_val[0])
        await w.start()
        try:
            assert w.state is AuthState.ACTIVE
            assert w.token is not None
            assert w.token.value == "abc"
            assert r.calls == 1
        finally:
            await w.stop()

    async def test_start_twice_raises(self):
        r = ScriptedRefresher([_tok("abc", 100.0, 3600.0)])
        clock_val = [100.0]
        w = JwtRefreshWorker(refresher=r, clock=lambda: clock_val[0])
        await w.start()
        try:
            with pytest.raises(RuntimeError):
                await w.start()
        finally:
            await w.stop()

    async def test_stop_reaches_stopped_state(self):
        r = ScriptedRefresher([_tok("abc", 100.0, 3600.0)])
        clock_val = [100.0]
        w = JwtRefreshWorker(refresher=r, clock=lambda: clock_val[0])
        await w.start()
        await w.stop()
        assert w.state is AuthState.STOPPED

    async def test_subscribers_notified_of_state(self):
        r = ScriptedRefresher([_tok("abc", 100.0, 3600.0)])
        clock_val = [100.0]
        w = JwtRefreshWorker(refresher=r, clock=lambda: clock_val[0])
        states: list[AuthState] = []
        w.subscribe(lambda s, t: states.append(s))
        await w.start()
        await w.stop()
        assert AuthState.REFRESHING in states
        assert AuthState.ACTIVE in states
        assert AuthState.STOPPED in states


class TestRefreshTiming:
    async def test_seconds_until_refresh_at_80_percent(self):
        clock_val = [100.0]
        w = JwtRefreshWorker(
            refresher=ScriptedRefresher([]),
            safety_ratio=0.8,
            clock=lambda: clock_val[0],
        )
        token = _tok("abc", issued=100.0, ttl=1000.0)
        # 80% of 1000s = 800s; at t=100, wait = 800s
        assert w._seconds_until_refresh(token) == 800.0
        clock_val[0] = 900.0
        # Now past the safety boundary - should return 0
        assert w._seconds_until_refresh(token) == 0.0
        clock_val[0] = 500.0
        assert w._seconds_until_refresh(token) == 400.0


class TestErrorPath:
    async def test_initial_refresh_failure_sets_error_state(self):
        r = ScriptedRefresher([RuntimeError("auth down")])
        w = JwtRefreshWorker(
            refresher=r, base_backoff=0.01, max_backoff=0.02
        )
        states: list[AuthState] = []
        w.subscribe(lambda s, t: states.append(s))
        # initial refresh will fail inside start()
        await w.start()
        try:
            # give the loop a moment to see the error state
            await asyncio.sleep(0.05)
            assert AuthState.ERROR in states
        finally:
            await w.stop()

    async def test_listener_exception_swallowed(self):
        r = ScriptedRefresher([_tok("abc", 100.0, 3600.0)])
        w = JwtRefreshWorker(refresher=r)

        def bad(state, tok):
            raise RuntimeError("listener broke")

        w.subscribe(bad)
        await w.start()
        try:
            assert w.state is AuthState.ACTIVE
        finally:
            await w.stop()

    async def test_refresher_returns_wrong_type_sets_error(self):
        class BadRefresher:
            async def refresh(self):
                return "not a token"

        w = JwtRefreshWorker(refresher=BadRefresher(), base_backoff=0.01, max_backoff=0.02)
        await w.start()
        try:
            assert w.state is AuthState.ERROR
        finally:
            await w.stop()


class TestRecovery:
    async def test_error_then_success_reaches_active(self):
        clock_val = [100.0]
        tok = _tok("abc", 100.0, 3600.0)
        r = ScriptedRefresher([RuntimeError("down"), tok])
        w = JwtRefreshWorker(
            refresher=r,
            base_backoff=0.01,
            max_backoff=0.02,
            clock=lambda: clock_val[0],
        )
        await w.start()
        try:
            # Give the retry loop a chance to land the second (successful) refresh.
            for _ in range(50):
                await asyncio.sleep(0.01)
                if w.state is AuthState.ACTIVE:
                    break
            assert w.state is AuthState.ACTIVE
            assert w.token is not None
            assert w.token.value == "abc"
        finally:
            await w.stop()

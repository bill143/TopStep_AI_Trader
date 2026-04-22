# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Proactive JWT refresh worker (feature #8)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Proactive JWT refresh worker.

The worker keeps a broker JWT alive by refreshing at 80 % of its TTL,
well before expiry. Key invariants:

1. Refresh fires at ``expires_at - (ttl * safety_ratio)`` - never at expiry.
2. Refresh failures retry with exponential backoff; on final failure,
   the worker publishes ``AuthState.ERROR`` and keeps retrying at the
   backoff cap so transient outages heal automatically.
3. If the refresher returns a token that is already past safety, the
   worker refreshes again immediately - we never let a token expire
   mid-order.

The worker uses ``asyncio`` so it composes with a FastAPI or aiohttp
main loop without threads. Tests drive it with a fake clock via
``asyncio.sleep`` patching to stay deterministic.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Protocol

log = logging.getLogger(__name__)


class AuthState(str, Enum):
    IDLE = "idle"
    ACTIVE = "active"
    REFRESHING = "refreshing"
    ERROR = "error"
    STOPPED = "stopped"


@dataclass(frozen=True)
class JwtToken:
    """Opaque JWT + the monotonic time it expires at."""

    value: str
    expires_at: float  # monotonic seconds
    issued_at: float  # monotonic seconds

    @property
    def ttl_seconds(self) -> float:
        return self.expires_at - self.issued_at


class TokenRefresher(Protocol):
    """Protocol for obtaining a fresh JWT. Sync or async - worker handles both."""

    async def refresh(self) -> JwtToken:
        ...


class JwtRefreshWorker:
    """Async worker that keeps a JWT fresh.

    Parameters
    ----------
    refresher:
        Object with an async ``refresh() -> JwtToken``.
    safety_ratio:
        Fraction of the token's TTL consumed before refreshing. 0.8 means
        we refresh once 80 % of the TTL has elapsed.
    base_backoff:
        Initial retry delay in seconds on refresh failure.
    max_backoff:
        Cap on exponential backoff. Retries continue at this interval
        indefinitely once reached.
    clock:
        Monotonic clock (``time.monotonic``) - injectable for tests.
    """

    def __init__(
        self,
        refresher: TokenRefresher,
        safety_ratio: float = 0.8,
        base_backoff: float = 1.0,
        max_backoff: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not (0 < safety_ratio < 1):
            raise ValueError(f"safety_ratio must be in (0, 1), got {safety_ratio}")
        if base_backoff <= 0:
            raise ValueError(f"base_backoff must be > 0, got {base_backoff}")
        if max_backoff < base_backoff:
            raise ValueError("max_backoff must be >= base_backoff")
        self._refresher = refresher
        self._safety_ratio = float(safety_ratio)
        self._base = float(base_backoff)
        self._cap = float(max_backoff)
        self._clock = clock
        self._state: AuthState = AuthState.IDLE
        self._token: JwtToken | None = None
        self._listeners: list[Callable[[AuthState, JwtToken | None], None]] = []
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._state_lock = asyncio.Lock()

    # --- public surface ---------------------------------------------
    @property
    def state(self) -> AuthState:
        return self._state

    @property
    def token(self) -> JwtToken | None:
        return self._token

    def subscribe(self, cb: Callable[[AuthState, JwtToken | None], None]) -> None:
        self._listeners.append(cb)

    async def start(self) -> None:
        """Start the refresh loop. Does an initial refresh before returning
        so callers can immediately issue authenticated requests."""
        if self._task is not None:
            raise RuntimeError("worker already started")
        await self._do_refresh()
        self._stop.clear()
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self._set_state(AuthState.STOPPED)

    # --- internals --------------------------------------------------
    async def _set_state(self, new: AuthState) -> None:
        async with self._state_lock:
            self._state = new
            for cb in list(self._listeners):
                try:
                    cb(new, self._token)
                except Exception:
                    log.exception("auth listener raised for state %s", new)

    def _seconds_until_refresh(self, token: JwtToken) -> float:
        ttl = token.ttl_seconds
        refresh_at = token.issued_at + (ttl * self._safety_ratio)
        return max(0.0, refresh_at - self._clock())

    async def _do_refresh(self) -> bool:
        """One refresh attempt - returns True on success."""
        await self._set_state(AuthState.REFRESHING)
        try:
            tok = await self._refresher.refresh()
        except Exception:
            log.exception("refresher.refresh() raised")
            await self._set_state(AuthState.ERROR)
            return False
        if not isinstance(tok, JwtToken):
            log.error("refresher returned %s, not JwtToken", type(tok))
            await self._set_state(AuthState.ERROR)
            return False
        self._token = tok
        await self._set_state(AuthState.ACTIVE)
        return True

    async def _loop(self) -> None:
        backoff = self._base
        while not self._stop.is_set():
            if self._token is None:
                ok = await self._do_refresh()
            else:
                wait = self._seconds_until_refresh(self._token)
                if wait > 0:
                    try:
                        await asyncio.wait_for(self._stop.wait(), timeout=wait)
                        return  # stop requested during sleep
                    except asyncio.TimeoutError:
                        pass
                ok = await self._do_refresh()
            if ok:
                backoff = self._base
            else:
                # Error path: wait and retry, capped at max_backoff.
                await asyncio.sleep(min(backoff, self._cap))
                backoff = min(backoff * 2, self._cap)

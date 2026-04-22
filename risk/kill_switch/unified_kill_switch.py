# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G6 - Unified kill-switch
# Source: TopStep rulebook + operator risk policy
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unified kill-switch / circuit breaker.

Triggers
--------
  * ``MANUAL``                 - operator button
  * ``TDD_BREACH``             - trailing drawdown ledger says so
  * ``MLL_BREACH``             - lifetime MLL guard says so
  * ``DAILY_LOSS_BREACH``      - daily loss > configured threshold
  * ``BROKER_DISCONNECT``      - broker link lost > tolerance
  * ``STALE_DATA``             - stale-bar guard alert
  * ``CONSECUTIVE_LOSSES``     - configurable streak limit

Action on trip (all steps async, best-effort):
  1. cancel every working order
  2. flatten every position (if ``flatten_on_trip=True``)
  3. latch the switch so every new order is blocked
  4. emit a ``KillSwitchTrip`` event

Re-enable requires ``reset(authoriser, mfa_token)`` - the MFA check is
delegated to an injected verifier so production can swap it for a real
TOTP / hardware-key flow. The module itself only enforces that a verifier
is present and rejects empty tokens.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Callable, Protocol

log = logging.getLogger(__name__)


class TripReason(str, Enum):
    MANUAL = "manual"
    TDD_BREACH = "tdd_breach"
    MLL_BREACH = "mll_breach"
    DAILY_LOSS_BREACH = "daily_loss_breach"
    BROKER_DISCONNECT = "broker_disconnect"
    STALE_DATA = "stale_data"
    CONSECUTIVE_LOSSES = "consecutive_losses"


class KillSwitchState(str, Enum):
    ARMED = "armed"       # ready, not tripped
    TRIPPED = "tripped"   # latched off; orders blocked


class KillSwitchBroker(Protocol):
    """Minimal broker surface the switch uses on trip."""

    async def cancel_all_working_orders(self) -> int:
        ...

    async def flatten_all_positions(self) -> int:
        ...


class MfaVerifier(Protocol):
    """Protocol for validating the MFA token on reset."""

    def verify(self, authoriser: str, token: str) -> bool:
        ...


@dataclass(frozen=True)
class KillSwitchTrip:
    """Event emitted on every trip."""

    reason: TripReason
    message: str
    orders_cancelled: int
    positions_flattened: int
    tripped_at_utc: datetime
    context: dict[str, str]


class UnifiedKillSwitch:
    """Thread-safe kill-switch with pluggable trigger evaluators."""

    DEFAULT_CONSECUTIVE_LOSS_LIMIT: int = 4

    def __init__(
        self,
        broker: KillSwitchBroker,
        mfa_verifier: MfaVerifier,
        sink: Callable[[KillSwitchTrip], None] | None = None,
        daily_loss_limit: Decimal | None = None,
        consecutive_loss_limit: int = DEFAULT_CONSECUTIVE_LOSS_LIMIT,
        flatten_on_trip: bool = True,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if consecutive_loss_limit <= 0:
            raise ValueError("consecutive_loss_limit must be > 0")
        if daily_loss_limit is not None and daily_loss_limit <= Decimal("0"):
            raise ValueError("daily_loss_limit must be > 0 when set")
        self._broker = broker
        self._mfa = mfa_verifier
        self._sink = sink
        self._daily_loss_limit = daily_loss_limit
        self._consecutive_limit = int(consecutive_loss_limit)
        self._flatten = bool(flatten_on_trip)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._state = KillSwitchState.ARMED
        self._last_trip: KillSwitchTrip | None = None
        self._consecutive_losses = 0
        self._lock = threading.RLock()

    # --- properties ------------------------------------------------------
    @property
    def state(self) -> KillSwitchState:
        return self._state

    @property
    def last_trip(self) -> KillSwitchTrip | None:
        return self._last_trip

    @property
    def orders_blocked(self) -> bool:
        return self._state is KillSwitchState.TRIPPED

    # --- trigger feeders -------------------------------------------------
    def record_trade_result(self, pnl: Decimal) -> None:
        """Feed per-trade P&L to the consecutive-losses tracker."""
        with self._lock:
            if pnl < Decimal("0"):
                self._consecutive_losses += 1
            else:
                self._consecutive_losses = 0

    @property
    def consecutive_losses(self) -> int:
        return self._consecutive_losses

    def check_consecutive_losses(self) -> bool:
        """Return True if the switch should trip on consecutive-losses now."""
        return self._consecutive_losses >= self._consecutive_limit

    def check_daily_loss(self, daily_loss: Decimal) -> bool:
        """Return True if the switch should trip on daily-loss."""
        if self._daily_loss_limit is None:
            return False
        return daily_loss <= -self._daily_loss_limit

    # --- trip / reset ----------------------------------------------------
    async def trip(
        self,
        reason: TripReason,
        message: str = "",
        context: dict[str, str] | None = None,
    ) -> KillSwitchTrip:
        """Trip the switch: cancel orders, optionally flatten, latch off."""
        with self._lock:
            if self._state is KillSwitchState.TRIPPED:
                # Idempotent - return existing trip record.
                assert self._last_trip is not None
                log.warning("kill-switch already tripped (reason=%s)", self._last_trip.reason)
                return self._last_trip

        # Perform broker actions outside the lock so we never block the poll loop.
        try:
            cancelled = await self._broker.cancel_all_working_orders()
        except Exception:
            log.exception("cancel_all_working_orders raised during trip")
            cancelled = 0
        flattened = 0
        if self._flatten:
            try:
                flattened = await self._broker.flatten_all_positions()
            except Exception:
                log.exception("flatten_all_positions raised during trip")
                flattened = 0

        with self._lock:
            self._state = KillSwitchState.TRIPPED
            trip = KillSwitchTrip(
                reason=reason,
                message=message,
                orders_cancelled=cancelled,
                positions_flattened=flattened,
                tripped_at_utc=self._clock(),
                context=dict(context or {}),
            )
            self._last_trip = trip

        if self._sink is not None:
            try:
                self._sink(trip)
            except Exception:
                log.exception("kill-switch sink raised")
        return trip

    def reset(self, authoriser: str, mfa_token: str) -> None:
        """Re-arm the switch. Requires a valid MFA token."""
        if not authoriser:
            raise ValueError("authoriser must be non-empty")
        if not mfa_token:
            raise ValueError("mfa_token must be non-empty")
        if not self._mfa.verify(authoriser, mfa_token):
            raise PermissionError(f"MFA verification failed for {authoriser!r}")
        with self._lock:
            self._state = KillSwitchState.ARMED
            self._consecutive_losses = 0

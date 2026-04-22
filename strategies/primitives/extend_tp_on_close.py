# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Extend-TP-on-close (feature #4)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Extend-TP-on-close take-profit ratchet.

When a bar closes *favourably beyond* the current take-profit, advance
the TP further in the trade's direction by a fixed number of ticks
(typically ``tp_multiple_of_n * ATR`` in ticks). The ratchet has three
invariants:

1. **Monotonic:** TP never retreats. A weaker bar does not pull it back.
2. **Bounded:** at most ``max_advances`` ratchets per trade; once the cap
   is reached, the TP is frozen until the trade closes.
3. **Trade-direction-aware:** long TPs move up, short TPs move down.

The module is pure state-tracking - it decides whether to advance and by
how much, but actually sending an ``edit_brackets`` call to the broker
is the caller's job.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class TradeDirection(str, Enum):
    LONG = "long"
    SHORT = "short"


@dataclass(frozen=True)
class BarClose:
    """A closed bar's close price for a symbol."""

    symbol: str
    close_price: Decimal


@dataclass(frozen=True)
class TpAdvance:
    """Decision to advance the take-profit to ``new_tp_price``."""

    old_tp_price: Decimal
    new_tp_price: Decimal
    advance_number: int
    ticks_advanced: int


class ExtendTpOnClose:
    """Per-trade TP ratchet.

    Create one instance per open trade.

    Parameters
    ----------
    direction:
        LONG or SHORT - determines which side of price TP moves.
    initial_tp_price:
        Starting take-profit level.
    tick_size:
        Minimum price increment (Decimal).
    advance_ticks:
        How many ticks to push TP on each advance.
    max_advances:
        Hard cap on ratchets. Once reached, TP is frozen.
    """

    def __init__(
        self,
        direction: TradeDirection,
        initial_tp_price: Decimal,
        tick_size: Decimal,
        advance_ticks: int,
        max_advances: int = 3,
    ) -> None:
        if tick_size <= Decimal("0"):
            raise ValueError(f"tick_size must be > 0, got {tick_size}")
        if advance_ticks <= 0:
            raise ValueError(f"advance_ticks must be > 0, got {advance_ticks}")
        if max_advances < 0:
            raise ValueError(f"max_advances must be >= 0, got {max_advances}")
        self._direction = direction
        self._tp_price = initial_tp_price
        self._initial_tp_price = initial_tp_price
        self._tick_size = tick_size
        self._advance_ticks = int(advance_ticks)
        self._max_advances = int(max_advances)
        self._advance_count = 0

    # --- properties -------------------------------------------------
    @property
    def current_tp_price(self) -> Decimal:
        return self._tp_price

    @property
    def advance_count(self) -> int:
        return self._advance_count

    @property
    def advances_remaining(self) -> int:
        return max(0, self._max_advances - self._advance_count)

    @property
    def is_capped(self) -> bool:
        return self._advance_count >= self._max_advances

    # --- decision logic ---------------------------------------------
    def _beyond_tp(self, close_price: Decimal) -> bool:
        """True when the close is favourable beyond the current TP."""
        if self._direction is TradeDirection.LONG:
            return close_price >= self._tp_price
        return close_price <= self._tp_price

    def _advance_price(self) -> Decimal:
        delta = Decimal(self._advance_ticks) * self._tick_size
        if self._direction is TradeDirection.LONG:
            return self._tp_price + delta
        return self._tp_price - delta

    def evaluate(self, bar: BarClose) -> TpAdvance | None:
        """Given a freshly-closed bar, return a ``TpAdvance`` if TP should move.

        Returns ``None`` when no advance is warranted (e.g. close did not
        breach TP, or the cap has been hit).
        """
        if self.is_capped:
            return None
        if not self._beyond_tp(bar.close_price):
            return None

        old = self._tp_price
        new = self._advance_price()
        self._tp_price = new
        self._advance_count += 1
        return TpAdvance(
            old_tp_price=old,
            new_tp_price=new,
            advance_number=self._advance_count,
            ticks_advanced=self._advance_ticks,
        )

    def reset(self) -> None:
        """Reset counter and TP (on new trade)."""
        self._tp_price = self._initial_tp_price
        self._advance_count = 0

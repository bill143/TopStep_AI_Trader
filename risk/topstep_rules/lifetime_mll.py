# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G2 - Lifetime Max Loss Limit
# Source: TopStep Combine / Funded rulebook (not any repo)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Lifetime Max Loss Limit (MLL) guard.

MLL is distinct from the Daily Loss Limit: it caps the *cumulative*
drawdown from the starting balance over the life of the account. Once
breached, the account is lost - no further orders may be placed until
a manual reset from compliance.

Pattern semantics
-----------------
* ``breached`` latches on the first equity reading <= ``mll_floor``.
* Once breached, it stays breached until ``manual_reset`` is called -
  a transient rebound above the floor does not un-latch.
* ``orders_blocked`` mirrors ``breached`` (policy, not mechanism):
  callers inspect it inside their pre-trade gate.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable


@dataclass(frozen=True)
class LifetimeMllVerdict:
    """Result of an equity evaluation against the MLL floor."""

    account_id: str
    starting_balance: Decimal
    mll_amount: Decimal
    mll_floor: Decimal
    current_equity: Decimal
    breached: bool
    orders_blocked: bool
    evaluated_at: datetime


class LifetimeMllGuard:
    """Latching lifetime-MLL guard.

    Parameters
    ----------
    account_id:
        Unique per-account identifier.
    starting_balance:
        Initial account balance.
    mll_amount:
        Allowed lifetime drawdown in USD. Floor = starting_balance - mll_amount.
    clock:
        Injectable UTC-aware datetime callable.
    """

    def __init__(
        self,
        account_id: str,
        starting_balance: Decimal,
        mll_amount: Decimal,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if starting_balance <= Decimal("0"):
            raise ValueError("starting_balance must be > 0")
        if mll_amount <= Decimal("0"):
            raise ValueError("mll_amount must be > 0")
        if mll_amount >= starting_balance:
            raise ValueError(
                f"mll_amount ({mll_amount}) cannot exceed starting_balance ({starting_balance})"
            )
        if not account_id:
            raise ValueError("account_id must be non-empty")
        self._account_id = account_id
        self._start = starting_balance
        self._mll = mll_amount
        self._floor = starting_balance - mll_amount
        self._breached = False
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    @property
    def floor(self) -> Decimal:
        return self._floor

    @property
    def breached(self) -> bool:
        return self._breached

    def evaluate(self, equity: Decimal) -> LifetimeMllVerdict:
        """Evaluate current equity against the MLL floor.

        Latches on first breach; transient rebounds above the floor do not reset.
        """
        if not isinstance(equity, Decimal):
            raise TypeError(f"equity must be Decimal, got {type(equity).__name__}")
        if equity <= self._floor:
            self._breached = True
        return LifetimeMllVerdict(
            account_id=self._account_id,
            starting_balance=self._start,
            mll_amount=self._mll,
            mll_floor=self._floor,
            current_equity=equity,
            breached=self._breached,
            orders_blocked=self._breached,
            evaluated_at=self._clock(),
        )

    def manual_reset(self) -> None:
        """Clear the breach latch (compliance-gated in production)."""
        self._breached = False

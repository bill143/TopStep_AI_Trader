# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G3 - Consistency rule (<=50% single-day P&L contribution)
# Source: TopStep Funded-account rulebook (not any repo)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""TopStep consistency rule.

TopStep funded accounts require that no single trading day's profit
exceeds 50% of the cumulative profit across all profitable days to
date. The rule is intended to prevent one monster day from dominating
a payout - a risk-management posture that forces consistency.

API
---
* ``record_day(date, realized_pnl)`` - call at EOD to append a day's result.
  Losses are allowed and simply go in as negative numbers.
* ``simulate(date, additional_pnl)`` - returns a verdict for a *hypothetical*
  EOD value on ``date`` (lets strategies pre-check whether a proposed trade's
  best-case profit would violate the rule).
* ``current_verdict`` - the current ``ConsistencyVerdict`` based on recorded days.

All Decimal math.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal


class ConsistencyAction(str, Enum):
    PASS = "pass"      # within limit
    SOFT_BLOCK = "soft_block"  # within warn band - warn but allow
    HARD_BLOCK = "hard_block"  # over limit - reject


@dataclass(frozen=True)
class DailyPnlRecord:
    trading_date: date
    realized_pnl: Decimal


@dataclass(frozen=True)
class ConsistencyVerdict:
    trading_date: date
    proposed_day_pnl: Decimal
    cumulative_profit: Decimal
    max_day_pnl: Decimal
    max_day_share: Decimal  # fraction in [0, 1+]
    limit_share: Decimal  # typically Decimal("0.5")
    action: ConsistencyAction
    reason: str


class ConsistencyRule:
    """Tracker + pre-trade simulator for the TopStep consistency rule.

    Parameters
    ----------
    limit_share:
        Max allowed fraction of cumulative profit on any single day.
        Default Decimal("0.5") per TopStep rulebook.
    warn_margin:
        Tolerance band below the hard limit where the rule returns
        SOFT_BLOCK (warn) rather than HARD_BLOCK. Default Decimal("0.05")
        -> warn at 0.45-0.50 for a 0.5 limit.
    mode:
        ``"hard"`` = over-limit is always HARD_BLOCK.
        ``"soft"`` = over-limit is SOFT_BLOCK (warn + allow override).
    """

    def __init__(
        self,
        limit_share: Decimal = Decimal("0.5"),
        warn_margin: Decimal = Decimal("0.05"),
        mode: Literal["hard", "soft"] = "hard",
    ) -> None:
        if not (Decimal("0") < limit_share < Decimal("1")):
            raise ValueError(f"limit_share must be in (0, 1), got {limit_share}")
        if warn_margin < Decimal("0") or warn_margin >= limit_share:
            raise ValueError(
                f"warn_margin must be in [0, limit_share={limit_share}), got {warn_margin}"
            )
        if mode not in ("hard", "soft"):
            raise ValueError(f"mode must be 'hard' or 'soft', got {mode!r}")
        self._limit = limit_share
        self._warn = warn_margin
        self._mode: Literal["hard", "soft"] = mode
        self._records: list[DailyPnlRecord] = []

    def record_day(self, trading_date: date, realized_pnl: Decimal) -> None:
        """Record an EOD P&L. Replaces any existing record for the same date."""
        if not isinstance(realized_pnl, Decimal):
            raise TypeError(f"realized_pnl must be Decimal, got {type(realized_pnl).__name__}")
        # Dedup per day - a re-post is an update.
        self._records = [r for r in self._records if r.trading_date != trading_date]
        self._records.append(DailyPnlRecord(trading_date, realized_pnl))

    # --- math -----------------------------------------------------------
    def _summarise(self, extra: DailyPnlRecord | None = None) -> tuple[Decimal, Decimal]:
        """Return (cumulative_profit, max_day_pnl) treating ``extra`` as an override.

        Cumulative profit sums only *profitable* days per the TopStep spec.
        Max day P&L is the largest profitable day.
        """
        records = [r for r in self._records if not (extra and r.trading_date == extra.trading_date)]
        if extra is not None:
            records = records + [extra]
        cumulative = sum(
            (r.realized_pnl for r in records if r.realized_pnl > Decimal("0")),
            Decimal("0"),
        )
        max_day = max(
            (r.realized_pnl for r in records if r.realized_pnl > Decimal("0")),
            default=Decimal("0"),
        )
        return cumulative, max_day

    def _verdict_from(
        self,
        trading_date: date,
        proposed_day_pnl: Decimal,
        cumulative: Decimal,
        max_day: Decimal,
    ) -> ConsistencyVerdict:
        if cumulative <= Decimal("0") or max_day <= Decimal("0"):
            share = Decimal("0")
            action = ConsistencyAction.PASS
            reason = "no profitable days yet"
        else:
            share = max_day / cumulative
            if share >= self._limit:
                # At-or-over the rule's hard limit. TopStep says "cannot exceed",
                # which is ambiguous at the boundary - we take the conservative
                # reading and treat exactly-at-limit as a block too.
                action = ConsistencyAction.HARD_BLOCK if self._mode == "hard" else ConsistencyAction.SOFT_BLOCK
                reason = f"max-day share {share:.2%} meets-or-exceeds limit {self._limit:.0%}"
            elif share >= (self._limit - self._warn):
                action = ConsistencyAction.SOFT_BLOCK
                reason = (
                    f"max-day share {share:.2%} within warn band "
                    f"({(self._limit - self._warn):.2%}-{self._limit:.0%})"
                )
            else:
                action = ConsistencyAction.PASS
                reason = f"max-day share {share:.2%} below warn band"
        return ConsistencyVerdict(
            trading_date=trading_date,
            proposed_day_pnl=proposed_day_pnl,
            cumulative_profit=cumulative,
            max_day_pnl=max_day,
            max_day_share=share,
            limit_share=self._limit,
            action=action,
            reason=reason,
        )

    @property
    def current_verdict(self) -> ConsistencyVerdict:
        if not self._records:
            return ConsistencyVerdict(
                trading_date=date.min,
                proposed_day_pnl=Decimal("0"),
                cumulative_profit=Decimal("0"),
                max_day_pnl=Decimal("0"),
                max_day_share=Decimal("0"),
                limit_share=self._limit,
                action=ConsistencyAction.PASS,
                reason="no days recorded",
            )
        last = max(self._records, key=lambda r: r.trading_date)
        cumulative, max_day = self._summarise()
        return self._verdict_from(
            last.trading_date, last.realized_pnl, cumulative, max_day
        )

    def simulate(self, trading_date: date, proposed_day_pnl: Decimal) -> ConsistencyVerdict:
        """Return the verdict that would result if ``trading_date`` closed at
        ``proposed_day_pnl``."""
        if not isinstance(proposed_day_pnl, Decimal):
            raise TypeError(f"proposed_day_pnl must be Decimal")
        extra = DailyPnlRecord(trading_date, proposed_day_pnl)
        cumulative, max_day = self._summarise(extra=extra)
        return self._verdict_from(trading_date, proposed_day_pnl, cumulative, max_day)

    @property
    def days_recorded(self) -> int:
        return len(self._records)

"""Promotion gate — paper-to-live eligibility check.

Per the mission quality floor: any model or strategy must accumulate
≥30 days of paper trading with a Sharpe ratio > 1.5 AND zero TopStep rule
breaches before it is allowed to contribute to live-mode decisions.

The gate is queried at ensemble-fusion time and at display time in the ``/ml``
UI page. It is a pure function of paper-trading metrics — no LLM involvement.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Iterable


log = logging.getLogger(__name__)


MIN_PAPER_DAYS: int = 30
MIN_SHARPE: float = 1.5
MAX_TOPSTEP_BREACHES: int = 0


class SourceKind(str, Enum):
    AGENT = "agent"
    DRL = "drl"
    KRONOS = "kronos"
    RULE = "rule"


@dataclass(frozen=True)
class DailyPaperResult:
    """One day of paper performance for a single source."""

    on_date: date
    pnl: Decimal
    topstep_breach: bool = False


@dataclass(frozen=True)
class EligibilityVerdict:
    source: SourceKind
    live_eligible: bool
    paper_days: int
    sharpe: float
    total_pnl: Decimal
    breaches: int
    reason: str


# --------------------------------------------------------------------------
# Pure calculations
# --------------------------------------------------------------------------


def _compute_sharpe(pnls: list[float]) -> float:
    """Annualised Sharpe with rf=0. Uses 252 trading days."""
    if len(pnls) < 2:
        return 0.0
    mean = sum(pnls) / len(pnls)
    var = sum((x - mean) ** 2 for x in pnls) / (len(pnls) - 1)
    sd = math.sqrt(var)
    if sd == 0:
        return 0.0
    return (mean / sd) * math.sqrt(252)


def _most_recent_days(results: Iterable[DailyPaperResult], n: int) -> list[DailyPaperResult]:
    sorted_results = sorted(results, key=lambda r: r.on_date)
    return sorted_results[-n:] if len(sorted_results) >= n else sorted_results


# --------------------------------------------------------------------------
# Public gate
# --------------------------------------------------------------------------


class PromotionGate:
    """Evaluates paper-trading results for live eligibility per source."""

    def __init__(
        self,
        *,
        min_paper_days: int = MIN_PAPER_DAYS,
        min_sharpe: float = MIN_SHARPE,
        max_breaches: int = MAX_TOPSTEP_BREACHES,
    ) -> None:
        if min_paper_days <= 0:
            raise ValueError("min_paper_days must be > 0")
        if min_sharpe <= 0:
            raise ValueError("min_sharpe must be > 0")
        if max_breaches < 0:
            raise ValueError("max_breaches must be >= 0")
        self._min_days = int(min_paper_days)
        self._min_sharpe = float(min_sharpe)
        self._max_breaches = int(max_breaches)

    def evaluate(
        self,
        source: SourceKind,
        results: Iterable[DailyPaperResult],
    ) -> EligibilityVerdict:
        recent = _most_recent_days(results, self._min_days)
        if len(recent) < self._min_days:
            return EligibilityVerdict(
                source=source,
                live_eligible=False,
                paper_days=len(recent),
                sharpe=0.0,
                total_pnl=Decimal("0"),
                breaches=sum(1 for r in recent if r.topstep_breach),
                reason=(
                    f"insufficient paper history: {len(recent)} days "
                    f"< required {self._min_days}"
                ),
            )

        pnls = [float(r.pnl) for r in recent]
        sharpe = _compute_sharpe(pnls)
        breaches = sum(1 for r in recent if r.topstep_breach)
        total = sum((r.pnl for r in recent), Decimal("0"))

        if breaches > self._max_breaches:
            return EligibilityVerdict(
                source=source,
                live_eligible=False,
                paper_days=len(recent),
                sharpe=sharpe,
                total_pnl=total,
                breaches=breaches,
                reason=f"{breaches} TopStep breach(es) in last {self._min_days} days",
            )

        if sharpe < self._min_sharpe:
            return EligibilityVerdict(
                source=source,
                live_eligible=False,
                paper_days=len(recent),
                sharpe=sharpe,
                total_pnl=total,
                breaches=breaches,
                reason=f"Sharpe {sharpe:.2f} < threshold {self._min_sharpe}",
            )

        return EligibilityVerdict(
            source=source,
            live_eligible=True,
            paper_days=len(recent),
            sharpe=sharpe,
            total_pnl=total,
            breaches=breaches,
            reason=(
                f"live-eligible: {len(recent)} days, Sharpe {sharpe:.2f}, "
                f"{breaches} breaches"
            ),
        )


# silence linter on imports retained for parity
_ = (datetime, timedelta, timezone)

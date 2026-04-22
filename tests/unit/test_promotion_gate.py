"""Promotion gate tests — all eligibility paths."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services.ml.promotion_gate import (
    DailyPaperResult,
    PromotionGate,
    SourceKind,
)


def _series(n_days: int, daily_pnl: Decimal, breach_days: int = 0) -> list[DailyPaperResult]:
    """Build n_days of paper results, optionally marking the first N as breaches."""
    today = date(2026, 4, 21)
    return [
        DailyPaperResult(
            on_date=today - timedelta(days=i),
            pnl=daily_pnl,
            topstep_breach=(i < breach_days),
        )
        for i in range(n_days)
    ]


class TestPromotionGate:
    def test_insufficient_history_not_eligible(self):
        gate = PromotionGate()
        results = _series(10, Decimal("100"))
        v = gate.evaluate(SourceKind.AGENT, results)
        assert v.live_eligible is False
        assert "insufficient paper history" in v.reason

    def test_breach_blocks_eligibility(self):
        gate = PromotionGate()
        results = _series(30, Decimal("100"), breach_days=1)
        v = gate.evaluate(SourceKind.DRL, results)
        assert v.live_eligible is False
        assert v.breaches == 1
        assert "breach" in v.reason.lower()

    def test_low_sharpe_blocks_eligibility(self):
        # All daily P&L = 1 dollar → std is 0 → Sharpe 0.
        gate = PromotionGate()
        results = _series(30, Decimal("1"))
        v = gate.evaluate(SourceKind.KRONOS, results)
        assert v.live_eligible is False
        assert "Sharpe" in v.reason

    def test_eligible_with_good_history(self):
        # Alternate +150/+50 gives non-zero std; mean 100, annualised Sharpe > 1.5.
        from datetime import timedelta

        today = date(2026, 4, 21)
        results = [
            DailyPaperResult(
                on_date=today - timedelta(days=i),
                pnl=Decimal("150") if i % 2 == 0 else Decimal("50"),
                topstep_breach=False,
            )
            for i in range(30)
        ]
        gate = PromotionGate()
        v = gate.evaluate(SourceKind.AGENT, results)
        assert v.live_eligible is True, f"reason: {v.reason}"
        assert v.paper_days == 30
        assert v.breaches == 0

    def test_uses_most_recent_window(self):
        """Old breaches shouldn't block if they fall outside the recent window."""
        from datetime import timedelta

        today = date(2026, 4, 21)
        # 31 days total; day 30 (oldest) has a breach, but window is last 30 → excludes it.
        results = [
            DailyPaperResult(
                on_date=today - timedelta(days=i),
                pnl=Decimal("150") if i % 2 == 0 else Decimal("50"),
                topstep_breach=(i == 30),
            )
            for i in range(31)
        ]
        gate = PromotionGate(min_paper_days=30)
        v = gate.evaluate(SourceKind.AGENT, results)
        assert v.live_eligible is True
        assert v.breaches == 0  # only most-recent 30 days counted

    def test_invalid_config_raises(self):
        with pytest.raises(ValueError):
            PromotionGate(min_paper_days=0)
        with pytest.raises(ValueError):
            PromotionGate(min_sharpe=0)
        with pytest.raises(ValueError):
            PromotionGate(max_breaches=-1)

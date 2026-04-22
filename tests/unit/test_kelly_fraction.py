# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §D - Kelly sizer
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for Kelly sizer."""

from __future__ import annotations

from decimal import Decimal

import pytest

from risk.position_sizing.kelly_fraction import kelly_contracts, kelly_fraction


class TestKellyFraction:
    def test_positive_edge_returns_positive_fraction(self):
        # 60% wins, 1:1 payoff -> Kelly = 0.20; quarter-Kelly = 0.05
        f = kelly_fraction(Decimal("0.6"), Decimal("100"), Decimal("100"),
                           fractional_multiplier=Decimal("0.25"), cap=Decimal("0.5"))
        assert f == Decimal("0.05")

    def test_no_edge_returns_zero(self):
        # 50% wins, 1:1 payoff -> Kelly = 0; zero edge
        assert kelly_fraction(Decimal("0.5"), Decimal("100"), Decimal("100")) == Decimal("0")

    def test_negative_edge_returns_zero(self):
        # 40% wins, 1:1 payoff -> negative Kelly -> 0
        assert kelly_fraction(Decimal("0.4"), Decimal("100"), Decimal("100")) == Decimal("0")

    def test_cap_applies(self):
        # Very favourable bet would blow past cap; ensure cap holds
        f = kelly_fraction(
            Decimal("0.9"), Decimal("200"), Decimal("50"),
            fractional_multiplier=Decimal("1"),
            cap=Decimal("0.1"),
        )
        assert f == Decimal("0.1")

    def test_rejects_invalid_win_rate(self):
        for wr in (Decimal("0"), Decimal("1"), Decimal("-0.1"), Decimal("1.1")):
            with pytest.raises(ValueError):
                kelly_fraction(wr, Decimal("1"), Decimal("1"))

    def test_rejects_zero_avg_win(self):
        with pytest.raises(ValueError):
            kelly_fraction(Decimal("0.6"), Decimal("0"), Decimal("1"))

    def test_rejects_zero_avg_loss(self):
        with pytest.raises(ValueError):
            kelly_fraction(Decimal("0.6"), Decimal("1"), Decimal("0"))

    def test_rejects_invalid_fractional(self):
        with pytest.raises(ValueError):
            kelly_fraction(Decimal("0.6"), Decimal("1"), Decimal("1"),
                           fractional_multiplier=Decimal("0"))

    def test_rejects_invalid_cap(self):
        with pytest.raises(ValueError):
            kelly_fraction(Decimal("0.6"), Decimal("1"), Decimal("1"),
                           cap=Decimal("1"))


class TestKellyContracts:
    def test_happy_path(self):
        # Equity 50000, quarter-Kelly fraction 0.05 on $1000 risk/contract -> 2 contracts
        n = kelly_contracts(
            equity_dollars=Decimal("50000"),
            win_rate=Decimal("0.6"),
            avg_win_dollars=Decimal("100"),
            avg_loss_dollars=Decimal("100"),
            per_contract_risk_dollars=Decimal("1000"),
            cap=Decimal("0.5"),
        )
        assert n == 2  # floor(50000 * 0.05 / 1000) = 2

    def test_insufficient_budget_returns_zero(self):
        n = kelly_contracts(
            equity_dollars=Decimal("100"),
            win_rate=Decimal("0.6"),
            avg_win_dollars=Decimal("100"),
            avg_loss_dollars=Decimal("100"),
            per_contract_risk_dollars=Decimal("1000"),
        )
        assert n == 0

    def test_zero_equity_returns_zero(self):
        n = kelly_contracts(
            equity_dollars=Decimal("0"),
            win_rate=Decimal("0.6"),
            avg_win_dollars=Decimal("100"),
            avg_loss_dollars=Decimal("100"),
            per_contract_risk_dollars=Decimal("1000"),
        )
        assert n == 0

    def test_rejects_bad_per_contract_risk(self):
        with pytest.raises(ValueError):
            kelly_contracts(
                equity_dollars=Decimal("10000"),
                win_rate=Decimal("0.6"),
                avg_win_dollars=Decimal("100"),
                avg_loss_dollars=Decimal("100"),
                per_contract_risk_dollars=Decimal("0"),
            )

    def test_no_edge_returns_zero_contracts(self):
        n = kelly_contracts(
            equity_dollars=Decimal("50000"),
            win_rate=Decimal("0.5"),
            avg_win_dollars=Decimal("100"),
            avg_loss_dollars=Decimal("100"),
            per_contract_risk_dollars=Decimal("100"),
        )
        assert n == 0

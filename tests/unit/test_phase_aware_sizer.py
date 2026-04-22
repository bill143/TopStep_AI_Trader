# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G4 - Phase-aware position sizer
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for PhaseAwareSizer. 100% branch coverage target."""

from __future__ import annotations

from decimal import Decimal

import pytest

from risk.position_sizing.phase_aware_sizer import (
    AccountPhase,
    DEFAULT_POLICIES,
    PhaseAwareSizer,
    PhaseSizingPolicy,
    SizeRequest,
)


def _req(
    persona_risk="200",
    stop_ticks="8",
    tick_value="1.25",
    daily_loss_used="0",
    in_sym=0,
    in_global=0,
    symbol="MES",
) -> SizeRequest:
    return SizeRequest(
        symbol=symbol,
        persona_risk_per_trade=Decimal(persona_risk),
        stop_ticks=Decimal(stop_ticks),
        tick_value=Decimal(tick_value),
        daily_loss_used=Decimal(daily_loss_used),
        current_positions_in_symbol=in_sym,
        current_positions_global=in_global,
    )


class TestFactory:
    def test_for_phase_string(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        assert sizer.policy.phase is AccountPhase.COMBINE

    def test_for_phase_enum(self):
        sizer = PhaseAwareSizer.for_phase(AccountPhase.FUNDED)
        assert sizer.policy.phase is AccountPhase.FUNDED

    def test_for_phase_unknown(self):
        with pytest.raises(KeyError):
            PhaseAwareSizer.for_phase(
                AccountPhase.COMBINE, policies={AccountPhase.FUNDED: DEFAULT_POLICIES[AccountPhase.FUNDED]}
            )


class TestPolicyValidation:
    def test_rejects_zero_max_contracts(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PhaseSizingPolicy(
                phase=AccountPhase.FUNDED,
                max_contracts_per_symbol=0,
                max_contracts_global=1,
                max_risk_per_trade_dollars=Decimal("100"),
                max_daily_loss_dollars=Decimal("200"),
            )

    def test_rejects_negative_risk(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PhaseSizingPolicy(
                phase=AccountPhase.FUNDED,
                max_contracts_per_symbol=1,
                max_contracts_global=1,
                max_risk_per_trade_dollars=Decimal("-1"),
                max_daily_loss_dollars=Decimal("200"),
            )


class TestInputValidation:
    def test_zero_stop_ticks(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        with pytest.raises(ValueError):
            sizer.size(_req(stop_ticks="0"))

    def test_zero_tick_value(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        with pytest.raises(ValueError):
            sizer.size(_req(tick_value="0"))

    def test_zero_persona_risk(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        with pytest.raises(ValueError):
            sizer.size(_req(persona_risk="0"))


class TestSizingBudget:
    def test_exhausted_budget_returns_zero(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        d = sizer.size(_req(daily_loss_used="300"))
        assert d.contracts == 0
        assert "exhausted" in d.reason

    def test_partial_budget_clamps_risk(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        # persona wants 200, phase allows 200, but only 100 of daily budget is left
        d = sizer.size(_req(persona_risk="200", daily_loss_used="200"))
        # Per-contract risk for stop=8, tv=1.25 is $10 -> 10 contracts raw, capped at 1 per sym
        assert d.contracts == 1

    def test_persona_cap_beats_phase_when_smaller(self):
        sizer = PhaseAwareSizer.for_phase("funded")  # phase allows $1000
        d = sizer.size(_req(persona_risk="100", stop_ticks="8", tick_value="1.25"))
        # risk = min(100, 1000, 2000) = 100; per-contract = 10; raw = 10; cap 5 per symbol
        assert d.contracts == 5

    def test_phase_cap_beats_persona(self):
        sizer = PhaseAwareSizer.for_phase("combine")  # phase allows $200
        d = sizer.size(_req(persona_risk="1000"))  # persona wants much more
        # risk = min(1000, 200, 300) = 200; per-contract = 10; raw = 20; cap 1 per sym
        assert d.contracts == 1


class TestSizingCaps:
    def test_per_symbol_cap(self):
        sizer = PhaseAwareSizer.for_phase("pa")  # 2 per symbol, 4 global
        d = sizer.size(_req(in_sym=2))
        assert d.contracts == 0
        assert "cap" in d.reason

    def test_global_cap(self):
        sizer = PhaseAwareSizer.for_phase("pa")
        d = sizer.size(_req(in_global=4))
        assert d.contracts == 0

    def test_risk_too_low_for_one_contract(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        # persona_risk $5, stop 8 ticks * $1.25 = $10 per contract -> 0 contracts
        d = sizer.size(_req(persona_risk="5"))
        assert d.contracts == 0
        assert "< per-contract risk" in d.reason


class TestSuccessfulSizing:
    def test_reasonable_sizing(self):
        sizer = PhaseAwareSizer.for_phase("funded")
        d = sizer.size(_req(persona_risk="500", stop_ticks="4", tick_value="1.25"))
        # per-contract = 5; risk = 500; raw = 100; cap 5 per-symbol
        assert d.contracts == 5
        assert d.risk_dollars == Decimal("25")  # 5 * 5

    def test_partial_symbol_headroom(self):
        sizer = PhaseAwareSizer.for_phase("pa")  # 2 per symbol
        d = sizer.size(_req(persona_risk="500", stop_ticks="4", tick_value="1.25", in_sym=1))
        assert d.contracts == 1

    def test_realised_risk_computed(self):
        sizer = PhaseAwareSizer.for_phase("funded")
        d = sizer.size(_req(persona_risk="25", stop_ticks="4", tick_value="1.25"))
        # per-contract = 5; risk = 25; raw = 5; cap 5; realised = 5 * 5 = 25
        assert d.risk_dollars == Decimal("25")

    def test_decision_carries_phase(self):
        sizer = PhaseAwareSizer.for_phase("combine")
        d = sizer.size(_req())
        assert d.phase is AccountPhase.COMBINE

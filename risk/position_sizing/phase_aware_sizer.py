# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Gap-fill G4 - Phase-aware position sizing
# Source: TopStep rulebook (not any repo)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Phase-aware position sizer.

Produces a contract quantity + max-risk envelope keyed by account phase
(Combine / PA / Funded). Each phase pulls from its own ``PhaseSizingPolicy``
so Combine can be strictest (preserve TDD at all costs) while Funded can
be the operator-defined full size.

Sizing formula
--------------
    risk_per_trade = min(persona.dollar_risk_per_trade,
                         phase.max_risk_per_trade_dollars,
                         daily_budget_remaining)
    ticks_for_stop = clamp_from_broker(symbol, proposed_stop_ticks)
    raw_contracts  = risk_per_trade / (ticks_for_stop * tick_value)
    contracts      = min(raw_contracts,
                         phase.max_contracts_per_symbol,
                         account.max_contracts_global)

The sizer returns ``0`` contracts when the budget is gone for the day -
that's a *soft* kill-switch at the sizing layer; the hard kill-switch
lives in ``risk/kill_switch``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AccountPhase(str, Enum):
    COMBINE = "combine"
    PA = "pa"
    FUNDED = "funded"


class PhaseSizingPolicy(BaseModel):
    """Hard caps for one account phase."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    phase: AccountPhase
    max_contracts_per_symbol: int = Field(gt=0)
    max_contracts_global: int = Field(gt=0)
    max_risk_per_trade_dollars: Decimal = Field(gt=Decimal("0"))
    max_daily_loss_dollars: Decimal = Field(gt=Decimal("0"))


@dataclass(frozen=True)
class SizeRequest:
    symbol: str
    persona_risk_per_trade: Decimal
    stop_ticks: Decimal
    tick_value: Decimal
    daily_loss_used: Decimal = Decimal("0")
    current_positions_in_symbol: int = 0
    current_positions_global: int = 0


@dataclass(frozen=True)
class SizeDecision:
    symbol: str
    contracts: int
    risk_dollars: Decimal
    reason: str
    phase: AccountPhase


DEFAULT_POLICIES: dict[AccountPhase, PhaseSizingPolicy] = {
    AccountPhase.COMBINE: PhaseSizingPolicy(
        phase=AccountPhase.COMBINE,
        max_contracts_per_symbol=1,
        max_contracts_global=2,
        max_risk_per_trade_dollars=Decimal("200"),
        max_daily_loss_dollars=Decimal("300"),
    ),
    AccountPhase.PA: PhaseSizingPolicy(
        phase=AccountPhase.PA,
        max_contracts_per_symbol=2,
        max_contracts_global=4,
        max_risk_per_trade_dollars=Decimal("500"),
        max_daily_loss_dollars=Decimal("800"),
    ),
    AccountPhase.FUNDED: PhaseSizingPolicy(
        phase=AccountPhase.FUNDED,
        max_contracts_per_symbol=5,
        max_contracts_global=10,
        max_risk_per_trade_dollars=Decimal("1000"),
        max_daily_loss_dollars=Decimal("2000"),
    ),
}


class PhaseAwareSizer:
    """Sizer bound to a specific account phase."""

    def __init__(self, policy: PhaseSizingPolicy) -> None:
        self._policy = policy

    @classmethod
    def for_phase(
        cls,
        phase: AccountPhase | Literal["combine", "pa", "funded"],
        policies: dict[AccountPhase, PhaseSizingPolicy] | None = None,
    ) -> "PhaseAwareSizer":
        if isinstance(phase, str):
            phase = AccountPhase(phase)
        table = policies or DEFAULT_POLICIES
        if phase not in table:
            raise KeyError(f"No policy for phase {phase!r}")
        return cls(table[phase])

    @property
    def policy(self) -> PhaseSizingPolicy:
        return self._policy

    def size(self, req: SizeRequest) -> SizeDecision:
        if req.stop_ticks <= Decimal("0"):
            raise ValueError(f"stop_ticks must be > 0, got {req.stop_ticks}")
        if req.tick_value <= Decimal("0"):
            raise ValueError(f"tick_value must be > 0, got {req.tick_value}")
        if req.persona_risk_per_trade <= Decimal("0"):
            raise ValueError("persona_risk_per_trade must be > 0")

        policy = self._policy

        budget_remaining = policy.max_daily_loss_dollars - req.daily_loss_used
        if budget_remaining <= Decimal("0"):
            return SizeDecision(
                symbol=req.symbol,
                contracts=0,
                risk_dollars=Decimal("0"),
                reason=f"daily loss budget exhausted ({req.daily_loss_used} / {policy.max_daily_loss_dollars})",
                phase=policy.phase,
            )

        risk = min(
            req.persona_risk_per_trade,
            policy.max_risk_per_trade_dollars,
            budget_remaining,
        )

        per_contract_risk = req.stop_ticks * req.tick_value
        raw_contracts = (risk / per_contract_risk).quantize(Decimal("1"), rounding=ROUND_FLOOR)
        if raw_contracts <= Decimal("0"):
            return SizeDecision(
                symbol=req.symbol,
                contracts=0,
                risk_dollars=Decimal("0"),
                reason=(
                    f"risk budget ${risk} < per-contract risk ${per_contract_risk} "
                    f"({req.stop_ticks} ticks * ${req.tick_value}/tick)"
                ),
                phase=policy.phase,
            )

        # Apply phase caps.
        sym_headroom = max(0, policy.max_contracts_per_symbol - req.current_positions_in_symbol)
        global_headroom = max(0, policy.max_contracts_global - req.current_positions_global)
        contracts = min(int(raw_contracts), sym_headroom, global_headroom)
        if contracts <= 0:
            reason = (
                f"phase cap reached - per-symbol headroom {sym_headroom}, "
                f"global headroom {global_headroom}"
            )
            return SizeDecision(
                symbol=req.symbol, contracts=0, risk_dollars=Decimal("0"),
                reason=reason, phase=policy.phase,
            )

        realised_risk = Decimal(contracts) * per_contract_risk
        return SizeDecision(
            symbol=req.symbol,
            contracts=contracts,
            risk_dollars=realised_risk,
            reason=f"sized to {contracts} contracts at ${realised_risk} risk",
            phase=policy.phase,
        )

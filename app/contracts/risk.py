# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - risk service contracts
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Risk service contracts - pre-trade + snapshot."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TopStepPhase = Literal["combine", "pa", "funded"]


class PreTradeVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    approved: bool
    projected_equity_on_stop: Decimal
    projected_risk_dollars: Decimal = Field(ge=Decimal("0"))
    tdd_breach_projected: bool = False
    mll_breach_projected: bool = False
    consistency_violation_projected: bool = False
    vetoes: tuple[str, ...] = ()
    evaluated_at: datetime


class RiskSnapshot(BaseModel):
    """Current rule state per account - fed to /ws/risk and /risk dashboard."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    account_id: str
    phase: TopStepPhase
    current_equity: Decimal
    tdd_floor: Decimal
    tdd_headroom: Decimal
    mll_floor: Decimal
    mll_headroom: Decimal
    daily_pnl: Decimal
    daily_pnl_limit: Decimal
    consistency_max_day_share_pct: Decimal
    consistency_limit_pct: Decimal
    kill_switch_state: Literal["armed", "tripped"]
    snapshot_at: datetime

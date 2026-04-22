"""Shared Pydantic output schemas used by multiple prompt modules."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AnalystNote(BaseModel):
    """Common shape for all four analyst nodes.

    Each analyst produces this; the ResearchManager synthesises them for the
    Bull/Bear researchers.
    """

    model_config = ConfigDict(extra="forbid")

    role: Literal[
        "market_analyst", "fundamental_analyst", "news_analyst", "sentiment_analyst"
    ]
    bias: Literal["bullish", "bearish", "neutral"]
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    key_observations: list[str] = Field(min_length=1, max_length=10)
    supporting_signals: dict[str, str] = Field(default_factory=dict)
    caveats: list[str] = Field(default_factory=list, max_length=5)
    summary: str = Field(min_length=1, max_length=2000)


class ResearchArgument(BaseModel):
    """Bull or bear researcher output — one side of the debate."""

    model_config = ConfigDict(extra="forbid")

    side: Literal["bull", "bear"]
    round_index: int = Field(ge=0)
    thesis: str = Field(min_length=1, max_length=500)
    supporting_points: list[str] = Field(min_length=1, max_length=8)
    strongest_counterpoint_rebuttal: str = Field(min_length=1, max_length=500)
    conviction: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    cites: list[str] = Field(default_factory=list, max_length=8)
    """References to analyst notes / memory entries that back the argument."""


class DecisionIntent(BaseModel):
    """Trader synthesizer output — a tentative OrderIntent recommendation."""

    model_config = ConfigDict(extra="forbid")

    direction: Literal["long", "short", "hold"]
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    target_size_contracts: int = Field(ge=0, le=50)
    stop_ticks: int = Field(ge=1, le=400)
    take_profit_ticks: int = Field(ge=1, le=800)
    rationale: str = Field(min_length=1, max_length=2000)
    risk_flags: list[str] = Field(default_factory=list, max_length=10)
    used_memory_ids: list[str] = Field(default_factory=list, max_length=10)


class RiskVerdict(BaseModel):
    """Risk-manager persona output — one of three personas votes."""

    model_config = ConfigDict(extra="forbid")

    persona: Literal["lewis_conservative", "damian_balanced", "joe_aggressive"]
    vote: Literal["approve", "approve_with_size_reduction", "veto"]
    adjusted_size_contracts: int | None = Field(default=None, ge=0, le=50)
    concern: str = Field(min_length=1, max_length=1000)
    cites_topstep_rule: list[Literal["tdd", "mll", "consistency", "news_blackout",
                                      "kill_switch", "concentration"]] = Field(default_factory=list)

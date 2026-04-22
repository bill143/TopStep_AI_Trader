# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - Agent service contracts (enescingoz fusion)
# SOURCE-inspired by: enescingoz/TradingAgents (Apache-2.0) - agent roster + decision shape
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Agent service contracts.

Every LangGraph node returns one of these typed payloads. The graph's
final output is an ``AgentDecision`` which the agent service wraps in an
``OrderIntent`` before posting to the risk service.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AgentRole = Literal[
    "market_analyst",
    "fundamentals_analyst",
    "news_analyst",
    "sentiment_analyst",
    "bull_researcher",
    "bear_researcher",
    "research_manager",
    "trader",
    "aggressive_debator",
    "conservative_debator",
    "neutral_debator",
    "portfolio_manager",
]


class AgentThought(BaseModel):
    """One streamable thought from one agent - used for /ws/agents feed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    role: AgentRole
    content: str
    timestamp: datetime
    token_usage: int = 0


class DebateTranscript(BaseModel):
    """Captured transcript of a Bull vs Bear (or risk-debate) round."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    run_id: UUID
    rounds: list[dict[str, str]] = Field(default_factory=list)
    concluded_at: datetime


class AgentDecision(BaseModel):
    """Final output of the agent graph - the ONLY shape the risk service accepts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    account_id: UUID
    symbol: str = Field(min_length=1, max_length=16)
    direction: Literal["long", "short", "flat", "hold"]
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    target_size_contracts: int = Field(ge=0)
    rationale: str = Field(min_length=1, max_length=4000)
    risk_flags: tuple[str, ...] = ()
    timeframe_minutes: int = Field(gt=0)
    debate_transcript_id: UUID | None = None
    emitted_at: datetime

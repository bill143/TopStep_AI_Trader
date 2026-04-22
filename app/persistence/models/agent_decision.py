"""AgentDecisionModel — every output of the agent graph."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base, TimestampMixin


DecisionDirectionEnum = SAEnum("long", "short", "hold", name="agent_decision_direction")


class AgentDecisionModel(Base, TimestampMixin):
    __tablename__ = "agent_decisions"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False, index=True)
    account_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    symbol: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(DecisionDirectionEnum, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    target_size_contracts: Mapped[int] = mapped_column(Integer, nullable=False)
    rationale: Mapped[str] = mapped_column(String(4096), nullable=False)
    risk_flags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    timeframe_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    debate_transcript_id: Mapped[UUID | None] = mapped_column(PgUUID(as_uuid=True), nullable=True)
    source_weights: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    token_usage: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    emitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

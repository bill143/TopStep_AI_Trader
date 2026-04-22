"""TopstepComplianceLog — immutable rule evaluation ledger.

Every TDD / MLL / consistency check writes one row. No UPDATE or DELETE paths
are exposed in the repository (only inserts).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base, TimestampMixin


RuleKindEnum = SAEnum(
    "trailing_drawdown", "lifetime_mll", "consistency", "news_blackout",
    "kill_switch", "pre_trade", "eod_flatten",
    name="topstep_rule_kind",
)


class TopstepComplianceLog(Base, TimestampMixin):
    __tablename__ = "topstep_compliance_log"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule: Mapped[str] = mapped_column(RuleKindEnum, nullable=False, index=True)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    headroom: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    context: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

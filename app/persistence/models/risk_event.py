"""RiskEvent — every risk gate verdict (approved or vetoed)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base, TimestampMixin


class RiskEvent(Base, TimestampMixin):
    __tablename__ = "risk_events"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    projected_equity_on_stop: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    projected_risk_dollars: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tdd_breach_projected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mll_breach_projected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consistency_violation_projected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    vetoes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    notes: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

"""PnlSnapshot — TimescaleDB hypertable.

One row per account per snapshot interval (typically 1 minute).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Numeric, PrimaryKeyConstraint
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base


class PnlSnapshot(Base):
    __tablename__ = "pnl_snapshots"
    __table_args__ = (
        PrimaryKeyConstraint("account_id", "captured_at", "id", name="pk_pnl_snapshots"),
    )

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    equity: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    unrealized_pnl: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tdd_headroom: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    mll_headroom: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    daily_pnl: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

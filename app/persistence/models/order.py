"""OrderModel — persisted OrderIntent.

One row per OrderIntent that passes the risk gate. Idempotent on
``(account_id, client_id)``.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.persistence.models.base import Base, TimestampMixin


if TYPE_CHECKING:
    from app.persistence.models.fill import FillModel


OrderStatusEnum = SAEnum(
    "pending", "working", "filled", "cancelled", "rejected",
    name="order_status",
)
OrderSourceEnum = SAEnum("strategy", "agent", "manual", "ensemble", name="order_source")
OrderDirectionEnum = SAEnum("long", "short", name="order_direction")


class OrderModel(Base, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("account_id", "client_id", name="uq_orders_account_client"),
    )

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[str] = mapped_column(String(64), nullable=False)
    run_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False, index=True)
    account_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    strategy_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("strategies.id", ondelete="SET NULL"),
        nullable=True,
    )
    agent_decision_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("agent_decisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    symbol: Mapped[str] = mapped_column(
        String(16), ForeignKey("symbols.symbol", ondelete="RESTRICT"), nullable=False, index=True
    )
    direction: Mapped[str] = mapped_column(OrderDirectionEnum, nullable=False)
    source: Mapped[str] = mapped_column(OrderSourceEnum, nullable=False)
    status: Mapped[str] = mapped_column(
        OrderStatusEnum, nullable=False, default="pending", index=True
    )
    contracts: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_price: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    stop_ticks: Mapped[int] = mapped_column(Integer, nullable=False)
    take_profit_ticks: Mapped[int] = mapped_column(Integer, nullable=False)
    broker: Mapped[str] = mapped_column(String(32), nullable=False, default="paper")
    broker_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    rejected_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    emitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    fills: Mapped[list["FillModel"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )

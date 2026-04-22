"""Account model + phase enum + phase history.

One row per TopStep account (Combine/PA/Funded). Every phase transition is
recorded immutably in ``AccountPhaseHistory`` for audit.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.persistence.models.base import Base, TimestampMixin


if TYPE_CHECKING:
    from app.persistence.models.api_key import ApiKeyEncrypted
    from app.persistence.models.user import User


AccountPhaseEnum = SAEnum("combine", "pa", "funded", name="account_phase")
BrokerBindingEnum = SAEnum(
    "paper", "tradovate", "rithmic", "ninjatrader_observe",
    name="broker_binding",
)


class AccountPhase:
    """Python-side enum for safer code reference."""

    COMBINE = "combine"
    PA = "pa"
    FUNDED = "funded"


class BrokerBinding:
    PAPER = "paper"
    TRADOVATE = "tradovate"
    RITHMIC = "rithmic"
    NINJATRADER_OBSERVE = "ninjatrader_observe"


class Account(Base, TimestampMixin):
    __tablename__ = "accounts"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    phase: Mapped[str] = mapped_column(AccountPhaseEnum, nullable=False, index=True)
    starting_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tdd_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    mll_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    consistency_limit_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("30.00")
    )
    broker_binding: Mapped[str] = mapped_column(
        BrokerBindingEnum, nullable=False, default="paper", server_default="paper"
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    owner: Mapped["User"] = relationship(back_populates="accounts")
    api_keys: Mapped[list["ApiKeyEncrypted"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )
    phase_history: Mapped[list["AccountPhaseHistory"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )


class AccountPhaseHistory(Base, TimestampMixin):
    __tablename__ = "account_phases"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_phase: Mapped[str | None] = mapped_column(AccountPhaseEnum, nullable=True)
    to_phase: Mapped[str] = mapped_column(AccountPhaseEnum, nullable=False)
    transitioned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(512), nullable=True)

    account: Mapped["Account"] = relationship(back_populates="phase_history")

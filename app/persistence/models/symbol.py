"""Symbol model — 16 supported futures with per-symbol specs."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base, TimestampMixin


class Symbol(Base, TimestampMixin):
    __tablename__ = "symbols"

    symbol: Mapped[str] = mapped_column(String(16), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    asset_class: Mapped[str] = mapped_column(String(32), nullable=False)
    tick_size: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    tick_value: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    commission_per_contract: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    multiplier: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    tradable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

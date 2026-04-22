"""MarketDataTick — TimescaleDB hypertable for tick-level quotes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, PrimaryKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base


class MarketDataTick(Base):
    __tablename__ = "market_data_ticks"
    __table_args__ = (
        PrimaryKeyConstraint("symbol", "tick_time", "seq", name="pk_market_data_ticks"),
    )

    symbol: Mapped[str] = mapped_column(
        String(16), ForeignKey("symbols.symbol", ondelete="CASCADE"), nullable=False, index=True
    )
    tick_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bid: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    ask: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    last: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    bid_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    ask_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="paper")

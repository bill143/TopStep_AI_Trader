"""MarketDataBar — TimescaleDB hypertable for OHLCV bars."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, Numeric, PrimaryKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base


class MarketDataBar(Base):
    __tablename__ = "market_data_bars"
    __table_args__ = (
        PrimaryKeyConstraint(
            "symbol", "timeframe_minutes", "bar_time",
            name="pk_market_data_bars",
        ),
    )

    symbol: Mapped[str] = mapped_column(
        String(16), ForeignKey("symbols.symbol", ondelete="CASCADE"), nullable=False, index=True
    )
    timeframe_minutes: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    bar_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    open: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="paper")

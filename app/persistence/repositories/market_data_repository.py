"""MarketDataRepository — hypertable bar inserts + range queries."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Iterable

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import MarketDataBarRecord
from app.persistence.models.market_data_bar import MarketDataBar


def _bar_to_record(b: MarketDataBar) -> MarketDataBarRecord:
    return MarketDataBarRecord(
        symbol=b.symbol,
        timeframe_minutes=b.timeframe_minutes,
        bar_time=b.bar_time,
        open=b.open,
        high=b.high,
        low=b.low,
        close=b.close,
        volume=b.volume,
        source=b.source,
    )


class MarketDataRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def upsert_bars(self, bars: Iterable[dict]) -> int:
        """Bulk insert bars idempotently (ON CONFLICT DO NOTHING on PK)."""
        rows = list(bars)
        if not rows:
            return 0
        stmt = insert(MarketDataBar).values(rows).on_conflict_do_nothing(
            index_elements=["symbol", "timeframe_minutes", "bar_time"]
        )
        result = await self._s.execute(stmt)
        return result.rowcount or 0

    async def get_bars_range(
        self,
        *,
        symbol: str,
        timeframe_minutes: int,
        start: datetime,
        end: datetime,
    ) -> list[MarketDataBarRecord]:
        result = await self._s.execute(
            select(MarketDataBar)
            .where(
                and_(
                    MarketDataBar.symbol == symbol,
                    MarketDataBar.timeframe_minutes == timeframe_minutes,
                    MarketDataBar.bar_time >= start,
                    MarketDataBar.bar_time <= end,
                )
            )
            .order_by(MarketDataBar.bar_time)
        )
        return [_bar_to_record(b) for b in result.scalars().all()]

    async def get_recent_bars(
        self,
        *,
        symbol: str,
        timeframe_minutes: int,
        limit: int = 300,
    ) -> list[MarketDataBarRecord]:
        result = await self._s.execute(
            select(MarketDataBar)
            .where(MarketDataBar.symbol == symbol)
            .where(MarketDataBar.timeframe_minutes == timeframe_minutes)
            .order_by(MarketDataBar.bar_time.desc())
            .limit(limit)
        )
        bars = list(result.scalars().all())
        bars.reverse()
        return [_bar_to_record(b) for b in bars]

    async def last_close(
        self, *, symbol: str, timeframe_minutes: int = 1
    ) -> Decimal | None:
        result = await self._s.execute(
            select(MarketDataBar.close)
            .where(MarketDataBar.symbol == symbol)
            .where(MarketDataBar.timeframe_minutes == timeframe_minutes)
            .order_by(MarketDataBar.bar_time.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        return row if row is not None else None

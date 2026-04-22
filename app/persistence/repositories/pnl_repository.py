"""PnlRepository — hypertable inserts + range queries."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import PnlSnapshotRecord
from app.persistence.models.pnl_snapshot import PnlSnapshot


def _to_record(p: PnlSnapshot) -> PnlSnapshotRecord:
    return PnlSnapshotRecord(
        id=p.id,
        account_id=p.account_id,
        captured_at=p.captured_at,
        equity=p.equity,
        realized_pnl=p.realized_pnl,
        unrealized_pnl=p.unrealized_pnl,
        tdd_headroom=p.tdd_headroom,
        mll_headroom=p.mll_headroom,
        daily_pnl=p.daily_pnl,
    )


class PnlRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def insert(
        self,
        *,
        account_id: UUID,
        captured_at: datetime,
        equity: Decimal,
        realized_pnl: Decimal,
        unrealized_pnl: Decimal,
        tdd_headroom: Decimal,
        mll_headroom: Decimal,
        daily_pnl: Decimal,
    ) -> PnlSnapshotRecord:
        p = PnlSnapshot(
            id=uuid4(),
            account_id=account_id,
            captured_at=captured_at,
            equity=equity,
            realized_pnl=realized_pnl,
            unrealized_pnl=unrealized_pnl,
            tdd_headroom=tdd_headroom,
            mll_headroom=mll_headroom,
            daily_pnl=daily_pnl,
        )
        self._s.add(p)
        await self._s.flush()
        return _to_record(p)

    async def latest_for_account(self, account_id: UUID) -> PnlSnapshotRecord | None:
        result = await self._s.execute(
            select(PnlSnapshot)
            .where(PnlSnapshot.account_id == account_id)
            .order_by(PnlSnapshot.captured_at.desc())
            .limit(1)
        )
        p = result.scalar_one_or_none()
        return _to_record(p) if p else None

    async def range_for_account(
        self,
        account_id: UUID,
        *,
        start: datetime,
        end: datetime,
    ) -> list[PnlSnapshotRecord]:
        result = await self._s.execute(
            select(PnlSnapshot)
            .where(
                and_(
                    PnlSnapshot.account_id == account_id,
                    PnlSnapshot.captured_at >= start,
                    PnlSnapshot.captured_at <= end,
                )
            )
            .order_by(PnlSnapshot.captured_at)
        )
        return [_to_record(p) for p in result.scalars().all()]

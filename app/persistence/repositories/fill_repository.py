"""FillRepository."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import FillRecord
from app.persistence.models.fill import FillModel


def _to_record(f: FillModel) -> FillRecord:
    return FillRecord(
        id=f.id,
        order_id=f.order_id,
        symbol=f.symbol,
        qty=f.qty,
        price=f.price,
        commission=f.commission,
        pnl=f.pnl,
        kind=f.kind,  # type: ignore[arg-type]
        at=f.at,
    )


class FillRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def insert(
        self,
        *,
        order_id: UUID,
        symbol: str,
        qty: int,
        price: Decimal,
        commission: Decimal,
        pnl: Decimal,
        kind: str,
        at: datetime,
    ) -> FillRecord:
        f = FillModel(
            order_id=order_id,
            symbol=symbol,
            qty=qty,
            price=price,
            commission=commission,
            pnl=pnl,
            kind=kind,
            at=at,
        )
        self._s.add(f)
        await self._s.flush()
        await self._s.refresh(f)
        return _to_record(f)

    async def list_for_order(self, order_id: UUID) -> list[FillRecord]:
        result = await self._s.execute(
            select(FillModel).where(FillModel.order_id == order_id).order_by(FillModel.at)
        )
        return [_to_record(f) for f in result.scalars().all()]

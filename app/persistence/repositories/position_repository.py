"""PositionRepository — live open positions per (account, symbol)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.orders import Position
from app.persistence.models.position import PositionModel


def _to_contract(p: PositionModel) -> Position:
    return Position(
        account_id=p.account_id,
        symbol=p.symbol,
        qty=p.qty,
        avg_price=p.avg_price,
        opened_at=p.opened_at,
        last_update_at=p.last_update_at,
    )


class PositionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_for_account(self, account_id: UUID) -> list[Position]:
        result = await self._s.execute(
            select(PositionModel).where(PositionModel.account_id == account_id)
        )
        return [_to_contract(p) for p in result.scalars().all()]

    async def get(self, account_id: UUID, symbol: str) -> Position | None:
        result = await self._s.execute(
            select(PositionModel)
            .where(PositionModel.account_id == account_id)
            .where(PositionModel.symbol == symbol)
        )
        row = result.scalar_one_or_none()
        return _to_contract(row) if row else None

    async def upsert(
        self,
        *,
        account_id: UUID,
        symbol: str,
        qty: int,
        avg_price: Decimal,
        at: datetime | None = None,
    ) -> Position:
        now = at or datetime.now(timezone.utc)
        stmt = (
            insert(PositionModel)
            .values(
                id=uuid4(),
                account_id=account_id,
                symbol=symbol,
                qty=qty,
                avg_price=avg_price,
                opened_at=now,
                last_update_at=now,
            )
            .on_conflict_do_update(
                constraint="uq_positions_account_symbol",
                set_={"qty": qty, "avg_price": avg_price, "last_update_at": now},
            )
        )
        await self._s.execute(stmt)
        return Position(
            account_id=account_id,
            symbol=symbol,
            qty=qty,
            avg_price=avg_price,
            opened_at=now,
            last_update_at=now,
        )

    async def delete(self, account_id: UUID, symbol: str) -> None:
        from sqlalchemy import delete as sa_delete

        await self._s.execute(
            sa_delete(PositionModel)
            .where(PositionModel.account_id == account_id)
            .where(PositionModel.symbol == symbol)
        )

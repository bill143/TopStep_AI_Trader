"""OrderRepository — persists OrderIntent + lifecycle."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.orders import OrderIntent
from app.persistence.domain import OrderRecord
from app.persistence.models.order import OrderModel


def _to_record(o: OrderModel) -> OrderRecord:
    return OrderRecord(
        id=o.id,
        client_id=o.client_id,
        run_id=o.run_id,
        account_id=o.account_id,
        strategy_id=o.strategy_id,
        agent_decision_id=o.agent_decision_id,
        symbol=o.symbol,
        direction=o.direction,  # type: ignore[arg-type]
        source=o.source,  # type: ignore[arg-type]
        status=o.status,  # type: ignore[arg-type]
        contracts=o.contracts,
        entry_price=o.entry_price,
        stop_ticks=o.stop_ticks,
        take_profit_ticks=o.take_profit_ticks,
        broker=o.broker,
        broker_order_id=o.broker_order_id,
        rejected_reason=o.rejected_reason,
        emitted_at=o.emitted_at,
        submitted_at=o.submitted_at,
        filled_at=o.filled_at,
    )


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create_from_intent(
        self,
        intent: OrderIntent,
        *,
        broker: str,
        client_id: str | None = None,
        agent_decision_id: UUID | None = None,
        strategy_id: UUID | None = None,
    ) -> OrderRecord:
        o = OrderModel(
            client_id=client_id or str(uuid4()),
            run_id=intent.run_id,
            account_id=intent.account_id,
            strategy_id=strategy_id,
            agent_decision_id=agent_decision_id,
            symbol=intent.symbol,
            direction=intent.direction,
            source=intent.source,
            status="pending",
            contracts=intent.contracts,
            entry_price=intent.entry_price,
            stop_ticks=intent.stop_ticks,
            take_profit_ticks=intent.take_profit_ticks,
            broker=broker,
            emitted_at=intent.emitted_at,
        )
        self._s.add(o)
        await self._s.flush()
        await self._s.refresh(o)
        return _to_record(o)

    async def mark_working(self, order_id: UUID, broker_order_id: str) -> None:
        await self._s.execute(
            update(OrderModel)
            .where(OrderModel.id == order_id)
            .values(
                status="working",
                broker_order_id=broker_order_id,
                submitted_at=datetime.now(timezone.utc),
            )
        )

    async def mark_filled(self, order_id: UUID) -> None:
        await self._s.execute(
            update(OrderModel)
            .where(OrderModel.id == order_id)
            .values(status="filled", filled_at=datetime.now(timezone.utc))
        )

    async def mark_rejected(self, order_id: UUID, reason: str) -> None:
        await self._s.execute(
            update(OrderModel)
            .where(OrderModel.id == order_id)
            .values(status="rejected", rejected_reason=reason)
        )

    async def mark_cancelled(self, order_id: UUID) -> None:
        await self._s.execute(
            update(OrderModel).where(OrderModel.id == order_id).values(status="cancelled")
        )

    async def get_by_id(self, order_id: UUID) -> OrderRecord | None:
        result = await self._s.execute(select(OrderModel).where(OrderModel.id == order_id))
        o = result.scalar_one_or_none()
        return _to_record(o) if o else None

    async def list_working_for_account(self, account_id: UUID) -> list[OrderRecord]:
        result = await self._s.execute(
            select(OrderModel)
            .where(OrderModel.account_id == account_id)
            .where(OrderModel.status.in_(("pending", "working")))
            .order_by(OrderModel.emitted_at.desc())
        )
        return [_to_record(o) for o in result.scalars().all()]

    async def list_recent_for_account(
        self, account_id: UUID, limit: int = 100
    ) -> list[OrderRecord]:
        result = await self._s.execute(
            select(OrderModel)
            .where(OrderModel.account_id == account_id)
            .order_by(OrderModel.emitted_at.desc())
            .limit(limit)
        )
        return [_to_record(o) for o in result.scalars().all()]

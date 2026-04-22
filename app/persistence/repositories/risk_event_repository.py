"""RiskEventRepository."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import RiskEventRecord
from app.persistence.models.risk_event import RiskEvent


def _to_record(r: RiskEvent) -> RiskEventRecord:
    return RiskEventRecord(
        id=r.id,
        account_id=r.account_id,
        order_id=r.order_id,
        approved=r.approved,
        projected_equity_on_stop=r.projected_equity_on_stop,
        projected_risk_dollars=r.projected_risk_dollars,
        tdd_breach_projected=r.tdd_breach_projected,
        mll_breach_projected=r.mll_breach_projected,
        consistency_violation_projected=r.consistency_violation_projected,
        vetoes=list(r.vetoes or []),
        notes=r.notes,
        evaluated_at=r.evaluated_at,
    )


class RiskEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def log(
        self,
        *,
        account_id: UUID,
        order_id: UUID | None,
        approved: bool,
        projected_equity_on_stop: Decimal,
        projected_risk_dollars: Decimal,
        tdd_breach_projected: bool,
        mll_breach_projected: bool,
        consistency_violation_projected: bool,
        vetoes: list[str],
        notes: str | None,
        evaluated_at: datetime,
    ) -> RiskEventRecord:
        r = RiskEvent(
            account_id=account_id,
            order_id=order_id,
            approved=approved,
            projected_equity_on_stop=projected_equity_on_stop,
            projected_risk_dollars=projected_risk_dollars,
            tdd_breach_projected=tdd_breach_projected,
            mll_breach_projected=mll_breach_projected,
            consistency_violation_projected=consistency_violation_projected,
            vetoes=list(vetoes),
            notes=notes,
            evaluated_at=evaluated_at,
        )
        self._s.add(r)
        await self._s.flush()
        await self._s.refresh(r)
        return _to_record(r)

    async def list_recent_for_account(
        self, account_id: UUID, limit: int = 100
    ) -> list[RiskEventRecord]:
        result = await self._s.execute(
            select(RiskEvent)
            .where(RiskEvent.account_id == account_id)
            .order_by(RiskEvent.evaluated_at.desc())
            .limit(limit)
        )
        return [_to_record(r) for r in result.scalars().all()]

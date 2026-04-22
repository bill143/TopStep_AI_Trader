"""AccountRepository."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import AccountRecord
from app.persistence.models.account import Account, AccountPhaseHistory


def _to_record(a: Account) -> AccountRecord:
    return AccountRecord(
        id=a.id,
        owner_id=a.owner_id,
        label=a.label,
        phase=a.phase,  # type: ignore[arg-type]
        starting_balance=a.starting_balance,
        tdd_amount=a.tdd_amount,
        mll_amount=a.mll_amount,
        consistency_limit_pct=a.consistency_limit_pct,
        broker_binding=a.broker_binding,  # type: ignore[arg-type]
        active=a.active,
        created_at=a.created_at,
    )


class AccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        owner_id: UUID,
        label: str,
        phase: str,
        starting_balance: Decimal,
        tdd_amount: Decimal,
        mll_amount: Decimal,
        consistency_limit_pct: Decimal = Decimal("30.00"),
    ) -> AccountRecord:
        a = Account(
            owner_id=owner_id,
            label=label,
            phase=phase,
            starting_balance=starting_balance,
            tdd_amount=tdd_amount,
            mll_amount=mll_amount,
            consistency_limit_pct=consistency_limit_pct,
        )
        self._s.add(a)
        await self._s.flush()
        self._s.add(
            AccountPhaseHistory(
                account_id=a.id,
                from_phase=None,
                to_phase=phase,
                transitioned_at=datetime.now(timezone.utc),
                reason="initial account creation",
            )
        )
        await self._s.flush()
        await self._s.refresh(a)
        return _to_record(a)

    async def get_by_id(self, account_id: UUID) -> AccountRecord | None:
        result = await self._s.execute(select(Account).where(Account.id == account_id))
        a = result.scalar_one_or_none()
        return _to_record(a) if a else None

    async def list_for_owner(self, owner_id: UUID) -> list[AccountRecord]:
        result = await self._s.execute(
            select(Account).where(Account.owner_id == owner_id).order_by(Account.created_at.desc())
        )
        return [_to_record(a) for a in result.scalars().all()]

    async def set_broker_binding(
        self,
        account_id: UUID,
        *,
        broker_binding: str,
    ) -> None:
        await self._s.execute(
            update(Account)
            .where(Account.id == account_id)
            .values(broker_binding=broker_binding)
        )

    async def transition_phase(
        self,
        account_id: UUID,
        *,
        to_phase: str,
        reason: str | None = None,
    ) -> None:
        result = await self._s.execute(select(Account).where(Account.id == account_id))
        a = result.scalar_one()
        self._s.add(
            AccountPhaseHistory(
                account_id=a.id,
                from_phase=a.phase,
                to_phase=to_phase,
                transitioned_at=datetime.now(timezone.utc),
                reason=reason,
            )
        )
        await self._s.execute(
            update(Account).where(Account.id == account_id).values(phase=to_phase)
        )

"""AuditEventRepository — append-only."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import AuditEventRecord
from app.persistence.models.audit_event import AuditEvent


def _to_record(a: AuditEvent) -> AuditEventRecord:
    return AuditEventRecord(
        id=a.id,
        actor_user_id=a.actor_user_id,
        action=a.action,
        object_kind=a.object_kind,
        object_id=a.object_id,
        reason=a.reason,
        ip_address=a.ip_address,
        user_agent=a.user_agent,
        meta=a.meta,
        occurred_at=a.occurred_at,
    )


class AuditEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def log(
        self,
        *,
        action: str,
        actor_user_id: UUID | None = None,
        object_kind: str | None = None,
        object_id: str | None = None,
        reason: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        meta: dict[str, Any] | None = None,
        occurred_at: datetime | None = None,
    ) -> AuditEventRecord:
        a = AuditEvent(
            actor_user_id=actor_user_id,
            action=action,
            object_kind=object_kind,
            object_id=object_id,
            reason=reason,
            ip_address=ip_address,
            user_agent=user_agent,
            meta=meta,
            occurred_at=occurred_at or datetime.now(timezone.utc),
        )
        self._s.add(a)
        await self._s.flush()
        await self._s.refresh(a)
        return _to_record(a)

    async def list_recent(
        self,
        *,
        action: str | None = None,
        actor_user_id: UUID | None = None,
        limit: int = 200,
    ) -> list[AuditEventRecord]:
        stmt = select(AuditEvent)
        if action is not None:
            stmt = stmt.where(AuditEvent.action == action)
        if actor_user_id is not None:
            stmt = stmt.where(AuditEvent.actor_user_id == actor_user_id)
        stmt = stmt.order_by(AuditEvent.occurred_at.desc()).limit(limit)
        result = await self._s.execute(stmt)
        return [_to_record(r) for r in result.scalars().all()]

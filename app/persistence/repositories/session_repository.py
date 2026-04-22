"""SessionRepository — auth refresh sessions (revocable)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import AuthSessionRecord
from app.persistence.models.auth_session import AuthSession


def _to_record(s: AuthSession) -> AuthSessionRecord:
    return AuthSessionRecord(
        id=s.id,
        user_id=s.user_id,
        refresh_token_hash=s.refresh_token_hash,
        user_agent=s.user_agent,
        ip_address=s.ip_address,
        expires_at=s.expires_at,
        revoked_at=s.revoked_at,
        created_at=s.created_at,
    )


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        user_id: UUID,
        refresh_token_hash: str,
        expires_at: datetime,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> AuthSessionRecord:
        row = AuthSession(
            user_id=user_id,
            refresh_token_hash=refresh_token_hash,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        self._s.add(row)
        await self._s.flush()
        await self._s.refresh(row)
        return _to_record(row)

    async def get_by_refresh_hash(self, refresh_token_hash: str) -> AuthSessionRecord | None:
        result = await self._s.execute(
            select(AuthSession).where(AuthSession.refresh_token_hash == refresh_token_hash)
        )
        row = result.scalar_one_or_none()
        return _to_record(row) if row else None

    async def revoke(self, session_id: UUID) -> None:
        await self._s.execute(
            update(AuthSession)
            .where(AuthSession.id == session_id)
            .values(revoked_at=datetime.now(timezone.utc))
        )

    async def revoke_all_for_user(self, user_id: UUID) -> int:
        result = await self._s.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id)
            .where(AuthSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
        return result.rowcount or 0

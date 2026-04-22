"""UserRepository — CRUD on users + lookup by email."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import UserRecord
from app.persistence.models.user import User


def _to_record(u: User) -> UserRecord:
    return UserRecord(
        id=u.id,
        email=u.email,
        password_hash=u.password_hash,
        role=u.role,  # type: ignore[arg-type]
        mfa_secret_encrypted=u.mfa_secret_encrypted,
        mfa_enabled=u.mfa_enabled,
        recovery_codes_hashed=u.recovery_codes_hashed,
        disabled_at=u.disabled_at,
        last_login_at=u.last_login_at,
        created_at=u.created_at,
        updated_at=u.updated_at,
    )


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        email: str,
        password_hash: str,
        role: str = "trader",
    ) -> UserRecord:
        u = User(email=email, password_hash=password_hash, role=role)
        self._s.add(u)
        await self._s.flush()
        await self._s.refresh(u)
        return _to_record(u)

    async def get_by_id(self, user_id: UUID) -> UserRecord | None:
        result = await self._s.execute(select(User).where(User.id == user_id))
        u = result.scalar_one_or_none()
        return _to_record(u) if u else None

    async def get_by_email(self, email: str) -> UserRecord | None:
        result = await self._s.execute(select(User).where(User.email == email))
        u = result.scalar_one_or_none()
        return _to_record(u) if u else None

    async def set_password_hash(self, user_id: UUID, password_hash: str) -> None:
        await self._s.execute(
            update(User).where(User.id == user_id).values(password_hash=password_hash)
        )

    async def set_mfa(
        self,
        user_id: UUID,
        *,
        secret_encrypted: str | None,
        enabled: bool,
        recovery_codes_hashed: str | None = None,
    ) -> None:
        values: dict = {
            "mfa_secret_encrypted": secret_encrypted,
            "mfa_enabled": enabled,
        }
        if recovery_codes_hashed is not None:
            values["recovery_codes_hashed"] = recovery_codes_hashed
        await self._s.execute(update(User).where(User.id == user_id).values(**values))

    async def stamp_login(self, user_id: UUID) -> None:
        await self._s.execute(
            update(User)
            .where(User.id == user_id)
            .values(last_login_at=datetime.now(timezone.utc))
        )

    async def disable(self, user_id: UUID) -> None:
        await self._s.execute(
            update(User)
            .where(User.id == user_id)
            .values(disabled_at=datetime.now(timezone.utc))
        )

    async def list_all(self) -> list[UserRecord]:
        result = await self._s.execute(select(User).order_by(User.created_at.desc()))
        return [_to_record(u) for u in result.scalars().all()]

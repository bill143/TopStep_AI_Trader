"""Auth stores — Protocol-based abstraction over user + session persistence.

Two concrete implementations ship:

* ``InMemoryUserStore`` — hermetic dict-based; used by the test suite so
  existing Step-3 tests continue to run without provisioning PostgreSQL.
* ``DbUserStore`` — production, async, backed by the SQLAlchemy repositories.

``create_app()`` binds the store onto ``app.state.user_store`` at startup.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.repositories.session_repository import SessionRepository
from app.persistence.repositories.user_repository import UserRepository


UserRole = Literal["admin", "trader", "viewer"]


@dataclass
class AuthUser:
    """Store-agnostic user record passed between store and router.

    Mutable on purpose — the in-memory store mutates; the DB store reads a
    fresh copy per call and writes changes back through repository methods.
    """

    id: UUID
    email: str
    password_hash: str
    role: UserRole
    mfa_secret: str | None = None
    mfa_enabled: bool = False
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_login_at: datetime | None = None
    failed_logins: int = 0
    # refresh-token tracking — store the set of active refresh-jti values.
    active_refresh_jtis: set[str] = field(default_factory=set)


class UserStore(ABC):
    """Auth store contract. Implemented by ``InMemoryUserStore`` and ``DbUserStore``."""

    @abstractmethod
    async def create(
        self, *, email: str, password_hash: str, role: UserRole
    ) -> AuthUser: ...

    @abstractmethod
    async def get_by_email(self, email: str) -> AuthUser | None: ...

    @abstractmethod
    async def get_by_id(self, user_id: UUID) -> AuthUser | None: ...

    @abstractmethod
    async def record_failed_login(self, user_id: UUID) -> None: ...

    @abstractmethod
    async def stamp_login(self, user_id: UUID) -> None: ...

    @abstractmethod
    async def set_mfa_secret(self, user_id: UUID, secret: str) -> None: ...

    @abstractmethod
    async def activate_mfa(self, user_id: UUID) -> None: ...

    @abstractmethod
    async def add_refresh_jti(self, user_id: UUID, jti: str) -> None: ...

    @abstractmethod
    async def remove_refresh_jti(self, user_id: UUID, jti: str) -> None: ...

    @abstractmethod
    async def clear_refresh_jtis(self, user_id: UUID) -> None: ...

    @abstractmethod
    async def has_refresh_jti(self, user_id: UUID, jti: str) -> bool: ...

    async def set_backup_codes(self, user_id: UUID, codes: list[str]) -> None:
        """Store MFA backup codes. Default no-op for stores that don't support it."""
        pass


# ---------------------------------------------------------------------------
# In-memory implementation — TEST-ONLY.
# ---------------------------------------------------------------------------


class InMemoryUserStore(UserStore):
    """Hermetic user store. Only bound in tests (and local dev without a DB).

    Lives under ``app.services.auth`` rather than ``tests/`` because
    ``create_app()`` binds it at startup when ``DATABASE_URL`` isn't
    configured — it is explicitly not a mock, it is a legitimate alternate
    adapter whose shortcoming is that state doesn't persist across restarts.
    """

    def __init__(self) -> None:
        self._by_email: dict[str, AuthUser] = {}
        self._by_id: dict[UUID, AuthUser] = {}

    async def create(
        self, *, email: str, password_hash: str, role: UserRole
    ) -> AuthUser:
        if email in self._by_email:
            raise ValueError(f"email {email!r} already registered")
        u = AuthUser(id=uuid4(), email=email, password_hash=password_hash, role=role)
        self._by_email[email] = u
        self._by_id[u.id] = u
        return u

    async def get_by_email(self, email: str) -> AuthUser | None:
        return self._by_email.get(email)

    async def get_by_id(self, user_id: UUID) -> AuthUser | None:
        return self._by_id.get(user_id)

    async def record_failed_login(self, user_id: UUID) -> None:
        u = self._by_id.get(user_id)
        if u:
            u.failed_logins += 1

    async def stamp_login(self, user_id: UUID) -> None:
        u = self._by_id.get(user_id)
        if u:
            u.failed_logins = 0
            u.last_login_at = datetime.now(timezone.utc)

    async def set_mfa_secret(self, user_id: UUID, secret: str) -> None:
        u = self._by_id.get(user_id)
        if u:
            u.mfa_secret = secret

    async def activate_mfa(self, user_id: UUID) -> None:
        u = self._by_id.get(user_id)
        if u:
            u.mfa_enabled = True

    async def add_refresh_jti(self, user_id: UUID, jti: str) -> None:
        u = self._by_id.get(user_id)
        if u:
            u.active_refresh_jtis.add(jti)

    async def remove_refresh_jti(self, user_id: UUID, jti: str) -> None:
        u = self._by_id.get(user_id)
        if u:
            u.active_refresh_jtis.discard(jti)

    async def clear_refresh_jtis(self, user_id: UUID) -> None:
        u = self._by_id.get(user_id)
        if u:
            u.active_refresh_jtis.clear()

    async def has_refresh_jti(self, user_id: UUID, jti: str) -> bool:
        u = self._by_id.get(user_id)
        return bool(u and jti in u.active_refresh_jtis)


# ---------------------------------------------------------------------------
# DB-backed implementation — PRODUCTION.
# ---------------------------------------------------------------------------


def _hash_jti(jti: str) -> str:
    """Hash a refresh-token jti so the DB never stores the raw value.

    SHA-256 hex is the ``sessions.refresh_token_hash`` format.
    """
    import hashlib

    return hashlib.sha256(jti.encode("utf-8")).hexdigest()


class DbUserStore(UserStore):
    """Production store. All methods take an ``AsyncSession`` via the factory."""

    def __init__(self, session_factory) -> None:  # type: ignore[no-untyped-def]
        """
        Parameters
        ----------
        session_factory:
            Callable returning an ``AsyncSession`` context manager. Tests can
            pass any factory; production passes
            ``app.persistence.session.AsyncSessionFactory``.
        """
        self._sf = session_factory

    async def _with_session(self, fn):  # type: ignore[no-untyped-def]
        async with self._sf() as session:  # type: AsyncSession
            try:
                result = await fn(session)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise

    async def create(
        self, *, email: str, password_hash: str, role: UserRole
    ) -> AuthUser:
        async def _do(session: AsyncSession) -> AuthUser:
            repo = UserRepository(session)
            existing = await repo.get_by_email(email)
            if existing is not None:
                raise ValueError(f"email {email!r} already registered")
            rec = await repo.create(email=email, password_hash=password_hash, role=role)
            return AuthUser(
                id=rec.id,
                email=rec.email,
                password_hash=rec.password_hash,
                role=rec.role,  # type: ignore[arg-type]
                mfa_secret=rec.mfa_secret_encrypted,
                mfa_enabled=rec.mfa_enabled,
                created_at=rec.created_at,
                last_login_at=rec.last_login_at,
            )

        return await self._with_session(_do)

    async def get_by_email(self, email: str) -> AuthUser | None:
        async def _do(session: AsyncSession) -> AuthUser | None:
            repo = UserRepository(session)
            rec = await repo.get_by_email(email)
            if rec is None:
                return None
            return AuthUser(
                id=rec.id,
                email=rec.email,
                password_hash=rec.password_hash,
                role=rec.role,  # type: ignore[arg-type]
                mfa_secret=rec.mfa_secret_encrypted,
                mfa_enabled=rec.mfa_enabled,
                created_at=rec.created_at,
                last_login_at=rec.last_login_at,
            )

        return await self._with_session(_do)

    async def get_by_id(self, user_id: UUID) -> AuthUser | None:
        async def _do(session: AsyncSession) -> AuthUser | None:
            repo = UserRepository(session)
            rec = await repo.get_by_id(user_id)
            if rec is None:
                return None
            return AuthUser(
                id=rec.id,
                email=rec.email,
                password_hash=rec.password_hash,
                role=rec.role,  # type: ignore[arg-type]
                mfa_secret=rec.mfa_secret_encrypted,
                mfa_enabled=rec.mfa_enabled,
                created_at=rec.created_at,
                last_login_at=rec.last_login_at,
            )

        return await self._with_session(_do)

    async def record_failed_login(self, user_id: UUID) -> None:
        # Failed-login counter is rate-limited at the middleware layer (slowapi).
        # We do not persist per-user counters in Step 4A; this is a no-op.
        return None

    async def stamp_login(self, user_id: UUID) -> None:
        async def _do(session: AsyncSession) -> None:
            repo = UserRepository(session)
            await repo.stamp_login(user_id)

        await self._with_session(_do)

    async def set_mfa_secret(self, user_id: UUID, secret: str) -> None:
        async def _do(session: AsyncSession) -> None:
            repo = UserRepository(session)
            await repo.set_mfa(user_id, secret_encrypted=secret, enabled=False)

        await self._with_session(_do)

    async def activate_mfa(self, user_id: UUID) -> None:
        async def _do(session: AsyncSession) -> None:
            repo = UserRepository(session)
            user = await repo.get_by_id(user_id)
            if user is None:
                raise ValueError(f"user {user_id} not found")
            await repo.set_mfa(
                user_id, secret_encrypted=user.mfa_secret_encrypted, enabled=True
            )

        await self._with_session(_do)

    async def add_refresh_jti(self, user_id: UUID, jti: str) -> None:
        async def _do(session: AsyncSession) -> None:
            from datetime import timedelta

            repo = SessionRepository(session)
            await repo.create(
                user_id=user_id,
                refresh_token_hash=_hash_jti(jti),
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
            )

        await self._with_session(_do)

    async def remove_refresh_jti(self, user_id: UUID, jti: str) -> None:
        async def _do(session: AsyncSession) -> None:
            repo = SessionRepository(session)
            rec = await repo.get_by_refresh_hash(_hash_jti(jti))
            if rec is not None and rec.user_id == user_id:
                await repo.revoke(rec.id)

        await self._with_session(_do)

    async def clear_refresh_jtis(self, user_id: UUID) -> None:
        async def _do(session: AsyncSession) -> None:
            repo = SessionRepository(session)
            await repo.revoke_all_for_user(user_id)

        await self._with_session(_do)

    async def has_refresh_jti(self, user_id: UUID, jti: str) -> bool:
        async def _do(session: AsyncSession) -> bool:
            repo = SessionRepository(session)
            rec = await repo.get_by_refresh_hash(_hash_jti(jti))
            if rec is None or rec.user_id != user_id or rec.revoked_at is not None:
                return False
            if rec.expires_at < datetime.now(timezone.utc):
                return False
            return True

        return await self._with_session(_do)

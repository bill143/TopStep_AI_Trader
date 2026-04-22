"""Async session factory + FastAPI dependency.

Usage from a FastAPI route::

    from app.persistence.session import get_session

    @router.get("/users/me")
    async def me(session: AsyncSession = Depends(get_session)):
        ...

Usage from a background task::

    async with AsyncSessionFactory() as session:
        ...
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.persistence.engine import get_engine


AsyncSessionFactory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=None,
    expire_on_commit=False,
    autoflush=False,
    class_=AsyncSession,
)


def _ensure_bound() -> None:
    """Bind the session factory to the process-wide engine on first use."""
    if AsyncSessionFactory.kw.get("bind") is None:
        AsyncSessionFactory.configure(bind=get_engine())


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency — yields a session, commits on success, rolls back on error."""
    _ensure_bound()
    async with AsyncSessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise

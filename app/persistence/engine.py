"""Async SQLAlchemy engine factory.

Single engine per process, created on first access. Settings are read from
``DatabaseSettings`` (env-driven). The engine is built with ``asyncpg`` as the
driver; connection pooling is tuned via env vars.
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.settings.base import DatabaseSettings, get_root_settings


def create_async_engine_from_settings(settings: DatabaseSettings) -> AsyncEngine:
    """Build an ``AsyncEngine`` from a ``DatabaseSettings`` instance.

    Extracted so tests can instantiate an engine against a disposable DB URL
    without hitting the process-wide cached engine.
    """
    return create_async_engine(
        settings.url.get_secret_value(),
        pool_size=settings.pool_size,
        max_overflow=settings.max_overflow,
        pool_timeout=settings.pool_timeout_seconds,
        echo=settings.echo,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Process-wide engine accessor. First call creates; subsequent calls cache."""
    return create_async_engine_from_settings(get_root_settings().database)


async def dispose_engine() -> None:
    """Dispose the cached engine (used at shutdown)."""
    engine = get_engine.__wrapped__() if hasattr(get_engine, "__wrapped__") else None
    if engine is not None:
        await engine.dispose()
    get_engine.cache_clear()

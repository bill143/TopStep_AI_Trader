"""Alembic async env.py.

Uses the project's async engine factory so migrations see the same settings as
the live app. Autogenerate targets ``Base.metadata`` so every model registered
in ``app.persistence.models`` is visible.
"""

from __future__ import annotations

import asyncio
import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import AsyncEngine

from app.persistence.engine import create_async_engine_from_settings
from app.persistence.models import Base  # noqa: F401  (registers all models)
from app.settings.base import get_root_settings


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

logger = logging.getLogger("alembic.env")

target_metadata = Base.metadata


def _get_url() -> str:
    """Prefer the project's settings-derived URL; fall back to alembic.ini."""
    settings = get_root_settings().database
    return settings.url.get_secret_value() or config.get_main_option("sqlalchemy.url")


def run_migrations_offline() -> None:
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    settings = get_root_settings().database
    engine: AsyncEngine = create_async_engine_from_settings(settings)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())

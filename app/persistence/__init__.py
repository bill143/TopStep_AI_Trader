"""TopStep AI Trader — persistence layer.

Async SQLAlchemy 2.0 + asyncpg, Alembic-managed schema, TimescaleDB hypertables
for time-series, pgvector for agent memory embeddings.

Public surface:
    - ``engine``: async engine factory keyed on DATABASE_URL
    - ``session``: ``AsyncSessionFactory`` + FastAPI dependency
    - ``models``: SQLAlchemy 2.0 declarative models
    - ``repositories``: async data-access classes returning Pydantic domain models
"""

from app.persistence.engine import create_async_engine_from_settings, get_engine
from app.persistence.session import AsyncSessionFactory, get_session

__all__ = [
    "AsyncSessionFactory",
    "create_async_engine_from_settings",
    "get_engine",
    "get_session",
]

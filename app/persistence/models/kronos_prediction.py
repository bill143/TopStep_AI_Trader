"""KronosPrediction — post-hoc accuracy record for evaluator tracking."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base, TimestampMixin


class KronosPredictionRecord(Base, TimestampMixin):
    """Stores each Kronos prediction with its eventual actual outcome.

    The evaluator fills in ``actual_direction`` and ``accurate`` once the
    horizon elapses and the real bars arrive.
    """

    __tablename__ = "kronos_predictions"

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    symbol: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    horizon: Mapped[str] = mapped_column(String(8), nullable=False)
    predicted_direction: Mapped[str] = mapped_column(String(8), nullable=False)
    actual_direction: Mapped[str | None] = mapped_column(
        String(8), nullable=True, default=None
    )
    accurate: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, default=None
    )
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    evaluated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

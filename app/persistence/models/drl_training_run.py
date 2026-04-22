"""DrlTrainingRun — FinRL training run metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum as SAEnum, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models.base import Base, TimestampMixin


DrlAgentKindEnum = SAEnum("ppo", "sac", "td3", "a2c", name="drl_agent_kind")
DrlRunStatusEnum = SAEnum(
    "pending", "running", "completed", "failed", "cancelled",
    name="drl_run_status",
)


class DrlTrainingRun(Base, TimestampMixin):
    __tablename__ = "drl_training_runs"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    agent_kind: Mapped[str] = mapped_column(DrlAgentKindEnum, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        DrlRunStatusEnum, nullable=False, default="pending", index=True
    )
    symbol: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    hyperparams: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    reward_curve: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    final_metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    artifact_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)

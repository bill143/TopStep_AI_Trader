"""add kronos_predictions table for evaluator tracking

Revision ID: 0003_kronos_predictions
Revises: 0002_broker_binding
Create Date: 2026-04-22 18:00:00

Adds:
* ``kronos_predictions`` table for post-hoc accuracy tracking of Kronos
  forecasts. The evaluator compares predicted vs. actual direction and
  stores whether the prediction was accurate.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PgUUID


revision: str = "0003_kronos_predictions"
down_revision: Union[str, None] = "0002_broker_binding"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "kronos_predictions",
        sa.Column("id", PgUUID(as_uuid=True), primary_key=True),
        sa.Column("symbol", sa.String(16), nullable=False, index=True),
        sa.Column("timeframe", sa.String(8), nullable=False, index=True),
        sa.Column("horizon", sa.String(8), nullable=False),
        sa.Column("predicted_direction", sa.String(8), nullable=False),
        sa.Column("actual_direction", sa.String(8), nullable=True),
        sa.Column("accurate", sa.Boolean, nullable=True),
        sa.Column(
            "predicted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            index=True,
        ),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("kronos_predictions")

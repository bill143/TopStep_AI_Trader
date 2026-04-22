"""add accounts.broker_binding column

Revision ID: 0002_broker_binding
Revises: 0001_initial_schema
Create Date: 2026-04-22 09:00:00

Adds:
* Postgres enum ``broker_binding`` (paper | tradovate | rithmic | ninjatrader_observe)
* ``accounts.broker_binding`` column, default ``'paper'``

Backfill: every existing row becomes ``'paper'`` — Step 4A's paper-default
contract is preserved.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_broker_binding"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


BROKER_BINDING_VALUES = ("paper", "tradovate", "rithmic", "ninjatrader_observe")


def upgrade() -> None:
    broker_binding = sa.Enum(*BROKER_BINDING_VALUES, name="broker_binding")
    broker_binding.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "accounts",
        sa.Column(
            "broker_binding",
            broker_binding,
            nullable=False,
            server_default="paper",
        ),
    )


def downgrade() -> None:
    op.drop_column("accounts", "broker_binding")
    sa.Enum(name="broker_binding").drop(op.get_bind(), checkfirst=True)

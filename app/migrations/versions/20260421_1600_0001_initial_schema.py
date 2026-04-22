"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-04-21 16:00:00

Creates:
* ``timescaledb``, ``vector`` (pgvector), ``citext`` extensions
* All tables defined in ``app.persistence.models``
* Hypertable conversions for ``pnl_snapshots``, ``market_data_bars``, ``market_data_ticks``
* IVFFlat cosine index on ``agent_memory.embedding``
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

from app.persistence.models import Base


revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


HYPERTABLES: tuple[tuple[str, str, str], ...] = (
    ("pnl_snapshots", "captured_at", "INTERVAL '1 day'"),
    ("market_data_bars", "bar_time", "INTERVAL '1 day'"),
    ("market_data_ticks", "tick_time", "INTERVAL '1 hour'"),
)


def upgrade() -> None:
    # --- Extensions -----------------------------------------------------
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE")

    # --- Tables ---------------------------------------------------------
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    # --- Hypertables ----------------------------------------------------
    for table, time_column, chunk_interval in HYPERTABLES:
        op.execute(
            f"""
            SELECT create_hypertable(
                '{table}',
                '{time_column}',
                chunk_time_interval => {chunk_interval},
                if_not_exists => TRUE,
                migrate_data => TRUE
            );
            """
        )

    # --- pgvector index (IVFFlat, cosine) -------------------------------
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_agent_memory_embedding_cosine
        ON agent_memory
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100);
        """
    )

    # --- Composite indexes for common query paths -----------------------
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_orders_account_status_emitted "
        "ON orders (account_id, status, emitted_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_fills_order_at "
        "ON fills (order_id, at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_agent_decisions_account_emitted "
        "ON agent_decisions (account_id, emitted_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_risk_events_account_evaluated "
        "ON risk_events (account_id, evaluated_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_audit_events_actor_occurred "
        "ON audit_events (actor_user_id, occurred_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_topstep_compliance_account_rule_evaluated "
        "ON topstep_compliance_log (account_id, rule, evaluated_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_agent_memory_embedding_cosine")
    op.execute("DROP INDEX IF EXISTS ix_orders_account_status_emitted")
    op.execute("DROP INDEX IF EXISTS ix_fills_order_at")
    op.execute("DROP INDEX IF EXISTS ix_agent_decisions_account_emitted")
    op.execute("DROP INDEX IF EXISTS ix_risk_events_account_evaluated")
    op.execute("DROP INDEX IF EXISTS ix_audit_events_actor_occurred")
    op.execute("DROP INDEX IF EXISTS ix_topstep_compliance_account_rule_evaluated")
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
    op.execute("DROP EXTENSION IF EXISTS timescaledb CASCADE")
    op.execute("DROP EXTENSION IF EXISTS vector")
    op.execute("DROP EXTENSION IF EXISTS citext")

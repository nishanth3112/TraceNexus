"""backend core: vector extension, transactions, alerts, ingestion_state

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "transactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tx_hash", sa.String(66), nullable=False),
        sa.Column("log_index", sa.Integer(), nullable=True),
        sa.Column("block_number", sa.BigInteger(), nullable=False),
        sa.Column("block_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("from_address", sa.String(42), nullable=False),
        sa.Column("to_address", sa.String(42), nullable=False),
        sa.Column("token", sa.String(4), nullable=False),
        sa.Column("value", sa.Numeric(78, 0), nullable=False),
        sa.Column("decimals", sa.SmallInteger(), nullable=False),
        sa.Column("value_usd", sa.Double(), nullable=True),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("token IN ('ETH', 'USDT', 'USDC')", name="ck_transactions_token"),
    )
    op.create_index(
        "uq_transactions_tx_hash_log_index",
        "transactions",
        ["tx_hash", "log_index"],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )
    op.create_index("ix_transactions_block_time_id", "transactions", ["block_time", "id"])
    op.create_index("ix_transactions_from_address", "transactions", ["from_address"])
    op.create_index("ix_transactions_to_address", "transactions", ["to_address"])

    op.create_table(
        "alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "transaction_id",
            sa.Uuid(),
            sa.ForeignKey("transactions.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("address", sa.String(42), nullable=False),
        sa.Column("reasons", postgresql.ARRAY(sa.String(32)), nullable=False),
        sa.Column("risk_score", sa.Double(), nullable=True),
        sa.Column("risk_band", sa.String(8), nullable=True),
        sa.Column("value_usd", sa.Double(), nullable=True),
        sa.Column("list_hits", postgresql.JSONB(), nullable=False),
        sa.Column("address_risk", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint(
            "risk_band IS NULL OR risk_band IN ('low', 'medium', 'high')",
            name="ck_alerts_risk_band",
        ),
    )
    op.create_index("ix_alerts_created_at_id", "alerts", ["created_at", "id"])

    op.create_table(
        "ingestion_state",
        sa.Column("source", sa.String(8), primary_key=True),
        sa.Column("last_block", sa.BigInteger(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ingestion_state")
    op.drop_table("alerts")
    op.drop_table("transactions")
    # The vector extension stays: later migrations (PR-05's knowledge base) rely on it.

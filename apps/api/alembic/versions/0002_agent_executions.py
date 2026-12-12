"""agent_executions: one row per LLM gateway model attempt

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_executions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("investigation_id", sa.Uuid(), nullable=True),
        sa.Column("task", sa.String(16), nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(120), nullable=False),
        sa.Column("fallback", sa.Boolean(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(14, 8), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_code", sa.String(32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "task IN ('chat', 'triage', 'behavioral', 'policy', 'decision')",
            name="ck_agent_executions_task",
        ),
        sa.CheckConstraint(
            "provider IN ('google', 'openrouter')", name="ck_agent_executions_provider"
        ),
    )
    op.create_index(
        "ix_agent_executions_investigation_id", "agent_executions", ["investigation_id"]
    )
    op.create_index("ix_agent_executions_created_at", "agent_executions", ["created_at"])


def downgrade() -> None:
    op.drop_table("agent_executions")

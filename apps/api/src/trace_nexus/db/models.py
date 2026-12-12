import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

EMBEDDING_DIM = 768  # gemini-embedding-001 at outputDimensionality=768; HNSW indexes cap at 2,000


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    """One ETH, USDT or USDC transfer. Rows without an alert are pruned after the window."""

    __tablename__ = "transactions"
    __table_args__ = (
        # Native ETH transfers have no log_index; NULLS NOT DISTINCT keeps them unique too.
        Index(
            "uq_transactions_tx_hash_log_index",
            "tx_hash",
            "log_index",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_transactions_block_time_id", "block_time", "id"),
        Index("ix_transactions_from_address", "from_address"),
        Index("ix_transactions_to_address", "to_address"),
        CheckConstraint("token IN ('ETH', 'USDT', 'USDC')", name="ck_transactions_token"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tx_hash: Mapped[str] = mapped_column(String(66))
    log_index: Mapped[int | None]
    block_number: Mapped[int] = mapped_column(BigInteger)
    block_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    from_address: Mapped[str] = mapped_column(String(42))
    to_address: Mapped[str] = mapped_column(String(42))
    token: Mapped[str] = mapped_column(String(4))
    value: Mapped[Decimal] = mapped_column(Numeric(78, 0))  # base units; uint256 fits
    decimals: Mapped[int] = mapped_column(SmallInteger)
    value_usd: Mapped[float | None] = mapped_column(Double)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    alert: Mapped["Alert | None"] = relationship(back_populates="transaction")


class Alert(Base):
    """A transfer that touched a listed address, or whose receiver the model scores high.
    Kept forever."""

    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_created_at_id", "created_at", "id"),
        CheckConstraint(
            "risk_band IS NULL OR risk_band IN ('low', 'medium', 'high')",
            name="ck_alerts_risk_band",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), unique=True)
    address: Mapped[str] = mapped_column(String(42))  # the flagged side of the transfer
    reasons: Mapped[list[str]] = mapped_column(ARRAY(String(32)))
    risk_score: Mapped[float | None] = mapped_column(Double)  # null until PR-01 scoring
    risk_band: Mapped[str | None] = mapped_column(String(8))
    value_usd: Mapped[float | None] = mapped_column(Double)
    list_hits: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)  # ListHit dicts at alert time
    address_risk: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # AddressRisk at alert time

    transaction: Mapped[Transaction] = relationship(back_populates="alert")


class IngestionState(Base):
    """Where each source's ingestion resumes, and when it last ran."""

    __tablename__ = "ingestion_state"

    source: Mapped[str] = mapped_column(String(8), primary_key=True)  # eth, usdt, usdc
    last_block: Mapped[int | None] = mapped_column(BigInteger)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class AgentExecution(Base):
    """One model attempt through the LLM gateway (a repair call is its own row). Kept forever."""

    __tablename__ = "agent_executions"
    __table_args__ = (
        Index("ix_agent_executions_investigation_id", "investigation_id"),
        Index("ix_agent_executions_created_at", "created_at"),
        CheckConstraint(
            "task IN ('chat', 'triage', 'behavioral', 'policy', 'decision')",
            name="ck_agent_executions_task",
        ),
        CheckConstraint(
            "provider IN ('google', 'openrouter')", name="ck_agent_executions_provider"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # No foreign key: investigations arrive in PR-06. Null for chat calls.
    investigation_id: Mapped[uuid.UUID | None]
    task: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(120))
    fallback: Mapped[bool] = mapped_column(Boolean)
    input_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(14, 8))
    success: Mapped[bool] = mapped_column(Boolean)
    error_code: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeChunk(Base):
    """One ~400-token chunk of a knowledge base document, with its embedding (PR-05 internal)."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        Index("uq_knowledge_chunks_doc_id_chunk_index", "doc_id", "chunk_index", unique=True),
        Index(
            "ix_knowledge_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    doc_id: Mapped[str] = mapped_column(String(64))
    chunk_index: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(200))  # shown as Evidence.source
    url: Mapped[str | None] = mapped_column(Text)
    team_written: Mapped[bool] = mapped_column(Boolean)
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))  # sha256 of the whole document
    token_count: Mapped[int] = mapped_column(Integer)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Investigation(Base):
    """One agent run on an alert, its report, and the analyst's decision. Kept forever."""

    __tablename__ = "investigations"
    __table_args__ = (
        # One live investigation per alert; a failed one can be re-run.
        Index(
            "uq_investigations_alert_id_live",
            "alert_id",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'awaiting_review', 'approved', 'rejected', 'failed')",
            name="ck_investigations_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    alert_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("alerts.id"))
    status: Mapped[str] = mapped_column(String(16))
    created_by: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    error_code: Mapped[str | None] = mapped_column(String(32))
    error_message: Mapped[str | None] = mapped_column(Text)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # InvestigationReport
    decision: Mapped[str | None] = mapped_column(String(8))
    note: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None] = mapped_column(String(32))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InvestigationEvent(Base):
    """Progress of a run, as the UI polls it. `seq` counts up within one investigation."""

    __tablename__ = "investigation_events"
    __table_args__ = (Index("uq_investigation_events_seq", "investigation_id", "seq", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    seq: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(16))
    agent: Mapped[str | None] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_messages_investigation_id", "investigation_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    evidence_ids: Mapped[list[str]] = mapped_column(ARRAY(String(16)))
    # clock_timestamp, not now(): rows written in one transaction still sort in write order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class AuditEntry(Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_investigation_id", "investigation_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investigations.id"))
    action: Mapped[str] = mapped_column(String(32))
    actor: Mapped[str] = mapped_column(String(32))  # a username or "system"
    role: Mapped[str | None] = mapped_column(String(16))  # null for "system"
    detail: Mapped[str] = mapped_column(Text)
    # clock_timestamp, not now(): rows written in one transaction still sort in write order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

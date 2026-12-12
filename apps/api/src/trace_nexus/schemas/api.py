"""Request and response shapes used only by the HTTP API (docs/api_contracts.md section 4)."""

import re
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from trace_nexus.schemas.enums import (
    AgentName,
    AlertReason,
    AuditAction,
    DecisionChoice,
    EventType,
    InvestigationStatus,
    RiskBand,
    Role,
    Token,
)
from trace_nexus.schemas.shared import (
    AddressRisk,
    ChatMessage,
    InvestigationReport,
    Transaction,
)

ADDRESS = re.compile(r"^0x[0-9a-f]{40}$")


def normalize_address(value: str) -> str:
    """Addresses are lowercase in the API; checksummed (mixed-case) input is accepted."""
    lowered = value.lower()
    if not ADDRESS.match(lowered):
        raise ValueError("must be 0x followed by 40 hex characters")
    return lowered


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


class PageQuery(BaseModel):
    limit: int = Field(50, ge=1, le=200)
    cursor: str | None = None


class TransactionQuery(PageQuery):
    token: Token | None = None
    address: str | None = None  # matches either side
    flagged: bool | None = None  # true: has an alert; false: has none
    min_usd: float | None = Field(None, ge=0)

    @field_validator("address")
    @classmethod
    def _address(cls, value: str | None) -> str | None:
        return None if value is None else normalize_address(value)


class AlertQuery(PageQuery):
    reason: AlertReason | None = None
    band: RiskBand | None = None  # unscored alerts match no band
    open: bool | None = None


class Alert(BaseModel):
    id: UUID
    created_at: datetime
    transaction_id: UUID
    tx_hash: str
    address: str
    reasons: list[AlertReason]
    risk_score: float | None  # null until the address is scored (PR-01)
    risk_band: RiskBand | None
    value_usd: float | None
    investigation_id: UUID | None
    investigation_status: InvestigationStatus | None


class AlertDetail(Alert):
    transaction: Transaction
    address_risk: AddressRisk | None  # null until the address is scored (PR-01)


class DashboardSummary(BaseModel):
    window_hours: int
    transactions_ingested: int
    alerts_open: int
    alerts_by_reason: dict[AlertReason, int]
    alerts_by_band: dict[RiskBand, int]  # scored alerts only
    investigations_by_status: dict[InvestigationStatus, int]
    last_ingested_at: datetime | None
    ingestion_mode: Literal["live", "replay"]


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    username: str
    role: Role
    expires_at: datetime


class InvestigationCreate(BaseModel):
    alert_id: UUID


class InvestigationCreated(BaseModel):
    id: UUID
    alert_id: UUID
    status: InvestigationStatus
    created_at: datetime


class InvestigationError(BaseModel):
    code: str  # interrupted | agent_error
    message: str


class Decision(BaseModel):
    decision: DecisionChoice
    note: str | None
    decided_by: str
    decided_at: datetime


class InvestigationDetail(BaseModel):
    id: UUID
    alert_id: UUID
    status: InvestigationStatus
    created_by: str
    created_at: datetime
    updated_at: datetime
    error: InvestigationError | None
    report: InvestigationReport | None
    chat: list[ChatMessage]
    decision: Decision | None


class Event(BaseModel):
    seq: int
    type: EventType
    agent: AgentName | None
    message: str
    data: dict[str, Any]
    created_at: datetime


class EventsQuery(BaseModel):
    after: int = Field(0, ge=0)


class EventsPage(BaseModel):
    items: list[Event]
    status: InvestigationStatus


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)


class DecisionRequest(BaseModel):
    decision: DecisionChoice
    note: str | None = Field(None, max_length=2000)


class DecisionResult(Decision):
    investigation_id: UUID
    status: InvestigationStatus


class AuditItem(BaseModel):
    id: UUID
    action: AuditAction
    actor: str  # a username or "system"
    role: Role | None  # null for "system"
    detail: str
    created_at: datetime


class ModelUsage(BaseModel):
    model: str
    provider: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    avg_latency_ms: int
    errors: int


class ReasonCount(BaseModel):
    reason: str
    calls: int


class EvalSetup(BaseModel):
    setup: str
    accuracy: float
    citation_rate: float | None
    avg_cost_usd: float
    avg_latency_ms: int


class LatestEval(BaseModel):
    run_at: datetime
    scenario_count: int
    setups: list[EvalSetup]


class IntelligenceSummary(BaseModel):
    total_calls: int
    total_cost_usd: float
    fallback_rate: float
    models: list[ModelUsage]
    routing_reasons: list[ReasonCount]
    latest_eval: LatestEval | None

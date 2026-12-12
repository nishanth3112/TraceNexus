"""Shared types from docs/api_contracts.md sections 3 and 5. Change both together."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from trace_nexus.schemas.enums import (
    AgentName,
    AlertReason,
    ChatRole,
    EventType,
    EvidenceKind,
    ListName,
    Recommendation,
    RiskBand,
    Token,
)


class Transaction(BaseModel):
    id: UUID
    tx_hash: str
    log_index: int | None  # None for native ETH transfers
    block_number: int
    block_time: datetime
    from_address: str
    to_address: str
    token: Token
    value: str = Field(pattern=r"^\d+$")  # base units; wei overflows JS numbers
    decimals: int
    value_usd: float | None  # approximate, display and filtering only
    alert_id: UUID | None


class ListHit(BaseModel):
    address: str
    list: ListName
    label: str | None
    list_date: date


class RiskFactor(BaseModel):
    feature: str
    value: float
    contribution: float
    description: str


class AddressRisk(BaseModel):
    address: str
    score: float = Field(ge=0, le=1)
    band: RiskBand
    top_factors: list[RiskFactor] = Field(max_length=5)
    list_hits: list[ListHit]
    model_version: str
    scored_at: datetime


class Evidence(BaseModel):
    id: str = Field(pattern=r"^E\d+$")
    kind: EvidenceKind
    summary: str
    source: str
    url: str | None


class Claim(BaseModel):
    text: str
    evidence_ids: list[str] = Field(min_length=1)


class InvestigationReport(BaseModel):
    recommendation: Recommendation
    risk_band: RiskBand
    summary: str
    claims: list[Claim]
    evidence: list[Evidence]


class AlertContext(BaseModel):
    investigation_id: UUID
    alert_id: UUID
    address: str
    reasons: list[AlertReason]
    transaction: Transaction
    address_risk: AddressRisk | None  # null until ingestion scores the address


class AgentEvent(BaseModel):
    type: EventType
    agent: AgentName | None
    message: str
    data: dict[str, Any] = {}


class ChatMessage(BaseModel):
    role: ChatRole
    content: str
    evidence_ids: list[str] = []


class ChatAnswer(BaseModel):
    answer: str
    evidence_ids: list[str]


class CallContext(BaseModel):
    investigation_id: UUID | None
    risk_band: RiskBand | None

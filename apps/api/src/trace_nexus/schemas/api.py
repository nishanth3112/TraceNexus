"""Request and response shapes used only by the HTTP API (docs/api_contracts.md section 4)."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from trace_nexus.schemas.enums import AlertReason, InvestigationStatus, RiskBand, Token
from trace_nexus.schemas.shared import AddressRisk, Transaction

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

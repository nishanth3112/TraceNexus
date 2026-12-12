"""Request and response shapes used only by the HTTP API (docs/api_contracts.md section 4)."""

import re

from pydantic import BaseModel, Field, field_validator

from trace_nexus.schemas.enums import Token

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

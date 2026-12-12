from typing import Annotated

from fastapi import APIRouter
from pydantic import AfterValidator

from trace_nexus.schemas.api import normalize_address
from trace_nexus.schemas.shared import AddressRisk
from trace_nexus.services import scoring

router = APIRouter(prefix="/api/addresses", tags=["addresses"])
Address = Annotated[str, AfterValidator(normalize_address)]


@router.get("/{address}/risk")
def address_risk(address: Address) -> AddressRisk:
    """Scores from the address's Etherscan history; a cache miss takes a few seconds."""
    return scoring.score_address(address)

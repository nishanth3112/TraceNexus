from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from trace_nexus.db.session import get_db
from trace_nexus.schemas.api import IntelligenceSummary
from trace_nexus.services import intelligence

router = APIRouter(prefix="/api/intelligence", tags=["intelligence"])


@router.get("/summary")
def summary(db: Annotated[Session, Depends(get_db)]) -> IntelligenceSummary:
    return intelligence.summary(db)

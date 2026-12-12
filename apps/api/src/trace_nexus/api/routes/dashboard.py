from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from trace_nexus.db.session import get_db
from trace_nexus.schemas.api import DashboardSummary
from trace_nexus.services import dashboard

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(db: Annotated[Session, Depends(get_db)]) -> DashboardSummary:
    return dashboard.summary(db)

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from trace_nexus.db.session import get_db
from trace_nexus.schemas.api import Alert, AlertDetail, AlertQuery, Page
from trace_nexus.services import alerts

router = APIRouter(prefix="/api/alerts", tags=["alerts"])
Db = Annotated[Session, Depends(get_db)]


@router.get("")
def list_alerts(q: Annotated[AlertQuery, Query()], db: Db) -> Page[Alert]:
    return alerts.list_alerts(db, q)


@router.get("/{alert_id}")
def get_alert(alert_id: UUID, db: Db) -> AlertDetail:
    return alerts.get_alert(db, alert_id)

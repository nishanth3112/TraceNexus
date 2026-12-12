from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from trace_nexus.api.deps import Analyst
from trace_nexus.db.session import get_db
from trace_nexus.schemas import api
from trace_nexus.schemas.shared import ChatAnswer
from trace_nexus.services import investigations

router = APIRouter(prefix="/api/investigations", tags=["investigations"])
Db = Annotated[Session, Depends(get_db)]


@router.post("", status_code=202)
def start(
    body: api.InvestigationCreate, user: Analyst, db: Db, tasks: BackgroundTasks
) -> api.InvestigationCreated:
    created = investigations.start(db, body.alert_id, user)
    tasks.add_task(investigations.run, created.id)
    return created


@router.get("/{investigation_id}")
def get(investigation_id: UUID, db: Db) -> api.InvestigationDetail:
    return investigations.get(db, investigation_id)


@router.get("/{investigation_id}/events")
def events(
    investigation_id: UUID, q: Annotated[api.EventsQuery, Query()], db: Db
) -> api.EventsPage:
    return investigations.events(db, investigation_id, q.after)


@router.post("/{investigation_id}/chat")
def chat(investigation_id: UUID, body: api.ChatRequest, user: Analyst, db: Db) -> ChatAnswer:
    return investigations.chat(db, investigation_id, user, body.message)


@router.post("/{investigation_id}/decision")
def decide(
    investigation_id: UUID, body: api.DecisionRequest, user: Analyst, db: Db
) -> api.DecisionResult:
    return investigations.decide(db, investigation_id, user, body)


@router.get("/{investigation_id}/audit")
def audit(
    investigation_id: UUID, q: Annotated[api.PageQuery, Query()], db: Db
) -> api.Page[api.AuditItem]:
    return investigations.audit(db, investigation_id, q)

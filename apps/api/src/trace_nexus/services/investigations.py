"""Investigations: background runs of PR-05's workflow, their events, chat, decision and audit log
(docs/api_contracts.md sections 4.4 to 4.8).

Runs happen outside any request, so they open their own sessions through `_session`, and commit
each event as it arrives so the UI's polling sees progress.
"""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from trace_nexus.api.errors import InvalidStateError, NotFoundError
from trace_nexus.db import models
from trace_nexus.db.session import SessionLocal
from trace_nexus.schemas import api
from trace_nexus.schemas.enums import AuditAction, EventType
from trace_nexus.schemas.enums import InvestigationStatus as Status
from trace_nexus.schemas.shared import (
    AgentEvent,
    AlertContext,
    ChatAnswer,
    ChatMessage,
    Evidence,
    InvestigationReport,
)
from trace_nexus.services.auth import User
from trace_nexus.services.pagination import decode_cursor, encode_cursor
from trace_nexus.services.transactions import to_schema as transaction_schema

logger = logging.getLogger(__name__)

_session: Callable[[], AbstractContextManager[Session]] = SessionLocal
SYSTEM = "system"
HAS_REPORT = {Status.AWAITING_REVIEW, Status.APPROVED, Status.REJECTED}


# shortcut: PR-05 isn't merged, so its functions are imported when called. Until it is, every run
# fails with agent_error. Import them at the top once PR-05 is on main.
def _run_workflow(alert: AlertContext, emit: Callable[[AgentEvent], None]) -> InvestigationReport:
    from trace_nexus.agents.workflow import run_investigation

    return run_investigation(alert, emit)


def _answer_chat(
    question: str, report: InvestigationReport, evidence: list[Evidence], history: list[ChatMessage]
) -> ChatAnswer:
    from trace_nexus.agents.chat import answer_chat

    return answer_chat(question, report, evidence, history)


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(microsecond=0)


def _get(db: Session, investigation_id: UUID) -> models.Investigation:
    investigation = db.get(models.Investigation, investigation_id)
    if investigation is None:
        raise NotFoundError("Investigation not found")
    return investigation


def _event(db: Session, investigation_id: UUID, event: AgentEvent) -> None:
    last = db.scalar(
        select(func.max(models.InvestigationEvent.seq)).where(
            models.InvestigationEvent.investigation_id == investigation_id
        )
    )
    db.add(
        models.InvestigationEvent(
            investigation_id=investigation_id,
            seq=(last or 0) + 1,
            **event.model_dump(mode="json"),
        )
    )
    db.flush()


def _status_event(db: Session, investigation_id: UUID, status: Status, message: str) -> None:
    data: dict[str, Any] = {"status": status}
    _event(
        db,
        investigation_id,
        AgentEvent(type=EventType.STATUS_CHANGED, agent=None, message=message, data=data),
    )


def _audit(
    db: Session, investigation_id: UUID, action: AuditAction, user: User | None, detail: str
) -> None:
    db.add(
        models.AuditEntry(
            investigation_id=investigation_id,
            action=action,
            actor=user.username if user else SYSTEM,
            role=user.role if user else None,
            detail=detail,
        )
    )


def _fail(db: Session, investigation: models.Investigation, code: str, message: str) -> None:
    investigation.status, investigation.error_code, investigation.error_message = (
        Status.FAILED,
        code,
        message,
    )
    _status_event(db, investigation.id, Status.FAILED, message)
    _audit(db, investigation.id, AuditAction.INVESTIGATION_FAILED, None, f"{code}: {message}")


def start(db: Session, alert_id: UUID, user: User) -> api.InvestigationCreated:
    if db.get(models.Alert, alert_id) is None:
        raise NotFoundError("Alert not found")
    investigation = models.Investigation(
        alert_id=alert_id, status=Status.QUEUED, created_by=user.username
    )
    try:
        with db.begin_nested():  # the unique index decides when two starts race
            db.add(investigation)
    except IntegrityError as exc:
        raise InvalidStateError("This alert already has an investigation") from exc
    _audit(db, investigation.id, AuditAction.INVESTIGATION_CREATED, user, f"alert {alert_id}")
    db.commit()
    return api.InvestigationCreated(
        id=investigation.id,
        alert_id=alert_id,
        status=Status.QUEUED,
        created_at=_utc(investigation.created_at),
    )


def _alert_context(db: Session, investigation: models.Investigation) -> AlertContext:
    alert = db.get(
        models.Alert, investigation.alert_id, options=[joinedload(models.Alert.transaction)]
    )
    assert alert is not None  # alert_id is a foreign key
    return AlertContext(
        investigation_id=investigation.id,
        alert_id=alert.id,
        address=alert.address,
        reasons=alert.reasons,
        transaction=transaction_schema(alert.transaction, alert.id),
        address_risk=alert.address_risk,
    )


def _claim(investigation_id: UUID) -> AlertContext | None:
    """queued -> running; None if the run was already taken or marked interrupted."""
    with _session() as db:
        claimed = db.execute(
            update(models.Investigation)
            .where(
                models.Investigation.id == investigation_id,
                models.Investigation.status == Status.QUEUED,
            )
            .values(status=Status.RUNNING)
        ).rowcount
        if not claimed:
            return None
        _status_event(db, investigation_id, Status.RUNNING, "Investigation started")
        context = _alert_context(db, _get(db, investigation_id))
        db.commit()
        return context


def run(investigation_id: UUID) -> None:
    """The background task: run the agents and store the report, or mark the run failed."""

    def emit(event: AgentEvent) -> None:
        with _session() as db:
            _event(db, investigation_id, event)
            db.commit()

    try:
        context = _claim(investigation_id)
        if context is None:
            return
        report = _run_workflow(context, emit)
    except Exception as exc:
        logger.exception("Investigation %s failed", investigation_id)
        with _session() as db:
            # The exception text can hold model output or internals, so only its type is shown.
            _fail(
                db,
                _get(db, investigation_id),
                "agent_error",
                f"The agents raised {type(exc).__name__}",
            )
            db.commit()
        return
    with _session() as db:
        investigation = _get(db, investigation_id)
        investigation.report = report.model_dump(mode="json")
        investigation.status = Status.AWAITING_REVIEW
        _status_event(db, investigation_id, Status.AWAITING_REVIEW, "Report ready for review")
        db.commit()


def mark_interrupted() -> int:
    """At startup: runs still queued or running were cut off by the restart. Returns how many."""
    with _session() as db:
        stuck = db.scalars(
            select(models.Investigation).where(
                models.Investigation.status.in_([Status.QUEUED, Status.RUNNING])
            )
        ).all()
        for investigation in stuck:
            _fail(db, investigation, "interrupted", "Server restarted during the run")
        db.commit()
        return len(stuck)


def _chat(db: Session, investigation_id: UUID) -> list[ChatMessage]:
    rows = db.scalars(
        select(models.ChatMessage)
        .where(models.ChatMessage.investigation_id == investigation_id)
        .order_by(models.ChatMessage.created_at, models.ChatMessage.id)
    )
    return [ChatMessage(role=m.role, content=m.content, evidence_ids=m.evidence_ids) for m in rows]


def _decision(investigation: models.Investigation) -> api.Decision | None:
    if investigation.decision is None or investigation.decided_by is None:
        return None
    assert investigation.decided_at is not None
    return api.Decision(
        decision=investigation.decision,
        note=investigation.note,
        decided_by=investigation.decided_by,
        decided_at=_utc(investigation.decided_at),
    )


def get(db: Session, investigation_id: UUID) -> api.InvestigationDetail:
    investigation = _get(db, investigation_id)
    error = None
    if investigation.error_code is not None:
        error = api.InvestigationError(
            code=investigation.error_code, message=investigation.error_message or ""
        )
    return api.InvestigationDetail(
        id=investigation.id,
        alert_id=investigation.alert_id,
        status=investigation.status,
        created_by=investigation.created_by,
        created_at=_utc(investigation.created_at),
        updated_at=_utc(investigation.updated_at),
        error=error,
        report=investigation.report,
        chat=_chat(db, investigation_id),
        decision=_decision(investigation),
    )


def events(db: Session, investigation_id: UUID, after: int) -> api.EventsPage:
    investigation = _get(db, investigation_id)
    rows = db.scalars(
        select(models.InvestigationEvent)
        .where(
            models.InvestigationEvent.investigation_id == investigation_id,
            models.InvestigationEvent.seq > after,
        )
        .order_by(models.InvestigationEvent.seq)
    )
    items = [
        api.Event(
            seq=e.seq,
            type=e.type,
            agent=e.agent,
            message=e.message,
            data=e.data,
            created_at=_utc(e.created_at),
        )
        for e in rows
    ]
    return api.EventsPage(items=items, status=investigation.status)


def chat(db: Session, investigation_id: UUID, user: User, message: str) -> ChatAnswer:
    investigation = _get(db, investigation_id)
    if investigation.status not in HAS_REPORT or investigation.report is None:
        raise InvalidStateError("Chat opens once the report is ready")
    report = InvestigationReport.model_validate(investigation.report)
    answer = _answer_chat(message, report, report.evidence, _chat(db, investigation_id))
    known = {e.id for e in report.evidence}
    answer.evidence_ids = [i for i in answer.evidence_ids if i in known]
    for role, content, cited in [
        ("analyst", message, []),
        ("assistant", answer.answer, answer.evidence_ids),
    ]:
        db.add(
            models.ChatMessage(
                investigation_id=investigation_id, role=role, content=content, evidence_ids=cited
            )
        )
        db.flush()  # one insert at a time, so the two rows get increasing timestamps
    _audit(db, investigation_id, AuditAction.CHAT_MESSAGE, user, message)
    db.commit()
    return answer


def decide(
    db: Session, investigation_id: UUID, user: User, body: api.DecisionRequest
) -> api.DecisionResult:
    _get(db, investigation_id)
    status = Status.APPROVED if body.decision == "approve" else Status.REJECTED
    # Conditional update: of two analysts deciding at once, exactly one wins.
    investigation = db.scalar(
        update(models.Investigation)
        .where(
            models.Investigation.id == investigation_id,
            models.Investigation.status == Status.AWAITING_REVIEW,
        )
        .values(
            status=status,
            decision=body.decision,
            note=body.note,
            decided_by=user.username,
            decided_at=func.now(),
        )
        .returning(models.Investigation)
    )
    if investigation is None:
        raise InvalidStateError("Only a report awaiting review can be decided")
    detail = f"{body.decision}: {body.note}" if body.note else str(body.decision)
    _audit(db, investigation_id, AuditAction.DECISION_RECORDED, user, detail)
    _status_event(db, investigation_id, status, f"Decision recorded: {body.decision}")
    db.commit()
    decision = _decision(investigation)
    assert decision is not None
    return api.DecisionResult(
        investigation_id=investigation_id, status=status, **decision.model_dump()
    )


def audit(db: Session, investigation_id: UUID, q: api.PageQuery) -> api.Page[api.AuditItem]:
    """Oldest first."""
    _get(db, investigation_id)
    stmt = select(models.AuditEntry).where(models.AuditEntry.investigation_id == investigation_id)
    if q.cursor is not None:
        stmt = stmt.where(
            tuple_(models.AuditEntry.created_at, models.AuditEntry.id) > decode_cursor(q.cursor)
        )
    rows = db.scalars(
        stmt.order_by(models.AuditEntry.created_at, models.AuditEntry.id).limit(q.limit + 1)
    ).all()
    page = rows[: q.limit]
    next_cursor = encode_cursor(page[-1].created_at, page[-1].id) if len(rows) > q.limit else None
    items = [
        api.AuditItem(
            id=a.id,
            action=a.action,
            actor=a.actor,
            role=a.role,
            detail=a.detail,
            created_at=_utc(a.created_at),
        )
        for a in page
    ]
    return api.Page(items=items, next_cursor=next_cursor)

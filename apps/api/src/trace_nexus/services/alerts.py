from datetime import UTC
from uuid import UUID

from sqlalchemy import Select, exists, select, tuple_
from sqlalchemy.orm import Session, joinedload

from trace_nexus.api.errors import NotFoundError
from trace_nexus.db.models import Alert, Investigation
from trace_nexus.schemas import api
from trace_nexus.schemas.api import AlertQuery, Page
from trace_nexus.services.pagination import decode_cursor, encode_cursor
from trace_nexus.services.transactions import to_schema as transaction_schema

# An alert shows its latest investigation, and is open until an investigation is decided.
_latest = (
    select(Investigation.id, Investigation.status)
    .where(Investigation.alert_id == Alert.id)
    .order_by(Investigation.created_at.desc(), Investigation.id.desc())
    .limit(1)
    .correlate(Alert)
)
LATEST_ID = _latest.with_only_columns(Investigation.id).scalar_subquery()
LATEST_STATUS = _latest.with_only_columns(Investigation.status).scalar_subquery()
IS_OPEN = ~exists().where(
    Investigation.alert_id == Alert.id, Investigation.status.in_(["approved", "rejected"])
)


def to_schema(alert: Alert, investigation_id: UUID | None, status: str | None) -> api.Alert:
    return api.Alert(
        id=alert.id,
        created_at=alert.created_at.astimezone(UTC).replace(microsecond=0),
        transaction_id=alert.transaction_id,
        tx_hash=alert.transaction.tx_hash,
        address=alert.address,
        reasons=alert.reasons,
        risk_score=alert.risk_score,
        risk_band=alert.risk_band,
        value_usd=alert.value_usd,
        investigation_id=investigation_id,
        investigation_status=status,
    )


def _filtered(stmt: Select, q: AlertQuery) -> Select:
    if q.reason is not None:
        stmt = stmt.where(Alert.reasons.contains([q.reason.value]))
    if q.band is not None:
        stmt = stmt.where(Alert.risk_band == q.band.value)
    if q.open is not None:
        stmt = stmt.where(IS_OPEN if q.open else ~IS_OPEN)
    if q.cursor is not None:
        stmt = stmt.where(tuple_(Alert.created_at, Alert.id) < decode_cursor(q.cursor))
    return stmt


def list_alerts(db: Session, q: AlertQuery) -> Page[api.Alert]:
    """Newest first; filters are optional and combine with AND."""
    stmt = select(Alert, LATEST_ID, LATEST_STATUS).options(joinedload(Alert.transaction))
    stmt = _filtered(stmt, q).order_by(Alert.created_at.desc(), Alert.id.desc()).limit(q.limit + 1)
    rows = db.execute(stmt).all()
    page = rows[: q.limit]
    next_cursor = None
    if len(rows) > q.limit:
        next_cursor = encode_cursor(page[-1][0].created_at, page[-1][0].id)
    return Page(items=[to_schema(*row) for row in page], next_cursor=next_cursor)


def get_alert(db: Session, alert_id: UUID) -> api.AlertDetail:
    row = db.execute(
        select(Alert, LATEST_ID, LATEST_STATUS)
        .options(joinedload(Alert.transaction))
        .where(Alert.id == alert_id)
    ).one_or_none()
    if row is None:
        raise NotFoundError("Alert not found")
    alert = row[0]
    return api.AlertDetail(
        **to_schema(*row).model_dump(),
        transaction=transaction_schema(alert.transaction, alert.id),
        address_risk=alert.address_risk,
    )

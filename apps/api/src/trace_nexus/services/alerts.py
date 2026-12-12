from datetime import UTC
from uuid import UUID

from sqlalchemy import Select, false, select, tuple_
from sqlalchemy.orm import Session, joinedload

from trace_nexus.api.errors import NotFoundError
from trace_nexus.db.models import Alert
from trace_nexus.schemas import api
from trace_nexus.schemas.api import AlertQuery, Page
from trace_nexus.services.pagination import decode_cursor, encode_cursor
from trace_nexus.services.transactions import to_schema as transaction_schema

# PR-06 adds the investigations table: until then no alert has an investigation, so every alert
# is open, and investigation_id / investigation_status are null.


def to_schema(alert: Alert) -> api.Alert:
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
        investigation_id=None,
        investigation_status=None,
    )


def _filtered(stmt: Select, q: AlertQuery) -> Select:
    if q.reason is not None:
        stmt = stmt.where(Alert.reasons.contains([q.reason.value]))
    if q.band is not None:
        stmt = stmt.where(Alert.risk_band == q.band.value)
    if q.open is False:  # every alert is open until PR-06
        stmt = stmt.where(false())
    if q.cursor is not None:
        stmt = stmt.where(tuple_(Alert.created_at, Alert.id) < decode_cursor(q.cursor))
    return stmt


def list_alerts(db: Session, q: AlertQuery) -> Page[api.Alert]:
    """Newest first; filters are optional and combine with AND."""
    stmt = _filtered(select(Alert).options(joinedload(Alert.transaction)), q)
    stmt = stmt.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(q.limit + 1)
    alerts = db.scalars(stmt).all()
    page = alerts[: q.limit]
    next_cursor = None
    if len(alerts) > q.limit:
        next_cursor = encode_cursor(page[-1].created_at, page[-1].id)
    return Page(items=[to_schema(a) for a in page], next_cursor=next_cursor)


def get_alert(db: Session, alert_id: UUID) -> api.AlertDetail:
    alert = db.get(Alert, alert_id, options=[joinedload(Alert.transaction)])
    if alert is None:
        raise NotFoundError("Alert not found")
    return api.AlertDetail(
        **to_schema(alert).model_dump(),
        transaction=transaction_schema(alert.transaction, alert.id),
        address_risk=alert.address_risk,
    )

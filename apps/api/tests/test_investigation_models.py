import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_alerts_api import add_alert

from trace_nexus.db.models import Investigation


def test_an_alert_has_at_most_one_live_investigation(db: Session) -> None:
    alert = add_alert(db, 1, ["sanctioned_counterparty"])
    db.add(Investigation(alert_id=alert.id, status="failed", created_by="analyst"))
    db.add(Investigation(alert_id=alert.id, status="running", created_by="analyst"))
    db.flush()  # a failed run doesn't block a new one
    db.add(Investigation(alert_id=alert.id, status="queued", created_by="analyst"))
    with pytest.raises(IntegrityError):
        db.flush()

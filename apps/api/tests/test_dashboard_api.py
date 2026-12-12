from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_alerts_api import add_alert
from test_transactions_api import add_tx

from trace_nexus.db.models import IngestionState
from trace_nexus.services import dashboard


def test_empty_dashboard(client: TestClient) -> None:
    assert client.get("/api/dashboard/summary").json() == {
        "window_hours": 48,
        "transactions_ingested": 0,
        "alerts_open": 0,
        "alerts_by_reason": {"sanctioned_counterparty": 0, "scam_counterparty": 0,
                             "ml_high_risk": 0},
        "alerts_by_band": {"low": 0, "medium": 0, "high": 0},
        "investigations_by_status": {"queued": 0, "running": 0, "awaiting_review": 0,
                                     "approved": 0, "rejected": 0, "failed": 0},
        "last_ingested_at": None,
        "ingestion_mode": "live",
    }  # fmt: skip


def test_counts(client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(dashboard, "prune_anchor", lambda _: now)
    add_tx(db, 1, block_time=now - timedelta(hours=1))
    add_tx(db, 2, block_time=now - timedelta(hours=47))
    add_tx(db, 3, block_time=now - timedelta(hours=60))  # outside the window
    add_alert(db, 4, ["sanctioned_counterparty"])  # unscored
    add_alert(db, 5, ["scam_counterparty", "ml_high_risk"], risk_score=0.9, risk_band="high")
    db.add_all([
        IngestionState(source="eth", last_run_at=datetime(2026, 12, 12, 11, 59, tzinfo=UTC)),
        IngestionState(source="usdt", last_run_at=datetime(2026, 12, 12, 11, 58, tzinfo=UTC)),
        IngestionState(source="usdc"),
    ])  # fmt: skip
    db.flush()

    body = client.get("/api/dashboard/summary").json()
    assert body["transactions_ingested"] == 4  # 1, 2 and the two alerted transfers (Dec 10)
    assert body["alerts_open"] == 2
    assert body["alerts_by_reason"] == {"sanctioned_counterparty": 1, "scam_counterparty": 1,
                                        "ml_high_risk": 1}  # fmt: skip
    assert body["alerts_by_band"] == {"low": 0, "medium": 0, "high": 1}  # unscored: no band
    assert body["last_ingested_at"] == "2026-12-12T11:59:00Z"


def test_reports_replay_mode(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dashboard.settings, "ingestion_mode", "replay")
    assert client.get("/api/dashboard/summary").json()["ingestion_mode"] == "replay"


def test_last_ingested_at_has_whole_seconds(client: TestClient, db: Session) -> None:
    db.add(IngestionState(source="eth", last_run_at=datetime(2026, 12, 12, 11, 59, 1, 654321,
                                                             tzinfo=UTC)))  # fmt: skip
    db.flush()
    assert client.get("/api/dashboard/summary").json()["last_ingested_at"] == "2026-12-12T11:59:01Z"

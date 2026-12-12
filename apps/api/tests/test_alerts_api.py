from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_transactions_api import CAROL, add_tx

from trace_nexus.db.models import Alert, Transaction

ALERT_KEYS = {
    "id", "created_at", "transaction_id", "tx_hash", "address", "reasons", "risk_score",
    "risk_band", "value_usd", "investigation_id", "investigation_status",
}  # fmt: skip
T0 = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)
ADDRESS_RISK = {
    "address": CAROL, "score": 0.91, "band": "high",
    "top_factors": [{"feature": "zero_value_token_share", "value": 0.38, "contribution": 0.21,
                     "description": "38% of token transfers are zero-value"}],
    "list_hits": [], "model_version": "lgbm-2026-12-10", "scored_at": "2026-12-10T14:03:15Z",
}  # fmt: skip


def add_alert(db: Session, n: int, reasons: list[str], **overrides: Any) -> Alert:
    tx = add_tx(db, n, to_address=CAROL)
    fields: dict[str, Any] = {
        "transaction_id": tx.id, "address": CAROL, "reasons": reasons,
        "value_usd": tx.value_usd, "list_hits": [], "created_at": T0 + timedelta(minutes=n),
    }  # fmt: skip
    alert = Alert(**(fields | overrides))
    db.add(alert)
    db.flush()
    return alert


@pytest.fixture
def alerts(db: Session) -> dict[str, Alert]:
    return {
        "sanctioned": add_alert(db, 1, ["sanctioned_counterparty"]),
        "scam_high": add_alert(db, 2, ["scam_counterparty"], risk_score=0.91, risk_band="high",
                               address_risk=ADDRESS_RISK),
        "scam_low": add_alert(db, 3, ["scam_counterparty", "ml_high_risk"], risk_score=0.2,
                              risk_band="low"),
    }  # fmt: skip


def ids(response: Any) -> list[str]:
    return [item["id"] for item in response.json()["items"]]


def test_list_is_newest_first_in_the_contract_shape(
    client: TestClient, alerts: dict[str, Alert]
) -> None:
    body = client.get("/api/alerts").json()
    assert body["next_cursor"] is None
    assert [i["id"] for i in body["items"]] == [
        str(alerts[n].id) for n in ("scam_low", "scam_high", "sanctioned")
    ]
    item = body["items"][2]
    assert set(item) == ALERT_KEYS
    assert item["created_at"] == "2026-12-10T14:01:00Z"
    assert item["reasons"] == ["sanctioned_counterparty"]
    assert item["risk_score"] is None and item["risk_band"] is None  # not scored yet
    assert item["investigation_id"] is None and item["investigation_status"] is None


def test_cursor_paging(client: TestClient, alerts: dict[str, Alert]) -> None:
    first = client.get("/api/alerts?limit=2").json()
    second = client.get(f"/api/alerts?limit=2&cursor={first['next_cursor']}").json()
    assert len(first["items"]) == 2 and second["next_cursor"] is None
    assert [i["id"] for i in second["items"]] == [str(alerts["sanctioned"].id)]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("reason=scam_counterparty", ["scam_low", "scam_high"]),
        ("reason=ml_high_risk", ["scam_low"]),
        ("band=high", ["scam_high"]),  # unscored alerts match no band
        ("open=true", ["scam_low", "scam_high", "sanctioned"]),  # no investigations before PR-06
        ("open=false", []),
        ("reason=scam_counterparty&band=low", ["scam_low"]),
    ],
)
def test_filters(
    client: TestClient, alerts: dict[str, Alert], query: str, expected: list[str]
) -> None:
    response = client.get(f"/api/alerts?{query}")
    assert response.status_code == 200
    assert ids(response) == [str(alerts[name].id) for name in expected]


@pytest.mark.parametrize("query", ["reason=nope", "band=extreme", "limit=201", "cursor=%%%"])
def test_bad_query_parameters_are_validation_errors(client: TestClient, query: str) -> None:
    response = client.get(f"/api/alerts?{query}")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_detail_adds_the_transaction_and_a_null_address_risk_until_scored(
    client: TestClient, alerts: dict[str, Alert], db: Session
) -> None:
    alert = alerts["sanctioned"]
    body = client.get(f"/api/alerts/{alert.id}").json()
    assert set(body) == ALERT_KEYS | {"transaction", "address_risk"}
    tx = db.get(Transaction, alert.transaction_id)
    assert tx is not None
    assert body["transaction"]["id"] == str(tx.id)
    assert body["transaction"]["alert_id"] == str(alert.id)
    assert body["tx_hash"] == tx.tx_hash
    assert body["address_risk"] is None


def test_detail_returns_the_saved_address_risk(
    client: TestClient, alerts: dict[str, Alert]
) -> None:
    body = client.get(f"/api/alerts/{alerts['scam_high'].id}").json()
    assert body["address_risk"]["score"] == 0.91
    assert body["address_risk"]["scored_at"] == "2026-12-10T14:03:15Z"


def test_unknown_alert_is_404(client: TestClient) -> None:
    response = client.get("/api/alerts/0d7a5b1e-8c3f-4e2a-9b6d-5f4e3c2b1a09")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_server_set_timestamps_have_whole_seconds_and_z(client: TestClient, db: Session) -> None:
    add_alert(db, 9, ["scam_counterparty"], created_at=None)  # database default: now()
    created_at = client.get("/api/alerts").json()["items"][0]["created_at"]
    assert created_at.endswith("Z") and "." not in created_at

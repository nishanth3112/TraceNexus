import pytest
from fastapi.testclient import TestClient
from test_ingestion import risk

from trace_nexus.main import app
from trace_nexus.schemas.shared import AddressRisk
from trace_nexus.services import scoring

ADDRESS = "0x" + "ab" * 20


@pytest.fixture
def scored(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    def score(address: str) -> AddressRisk:
        seen.append(address)
        return risk(address, 0.93)

    monkeypatch.setattr(scoring, "score_address", score)
    return seen


def test_returns_the_address_risk(client: TestClient, scored: list[str]) -> None:
    response = client.get(f"/api/addresses/{ADDRESS.upper().replace('0X', '0x')}/risk")
    assert response.status_code == 200
    body = response.json()
    assert (body["address"], body["score"], body["band"]) == (ADDRESS, 0.93, "high")
    assert scored == [ADDRESS]  # checksummed input is lowercased first


def test_a_malformed_address_is_422(client: TestClient, scored: list[str]) -> None:
    response = client.get("/api/addresses/0x123/risk")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert scored == []


def test_needs_a_token(client: TestClient) -> None:
    assert TestClient(app).get(f"/api/addresses/{ADDRESS}/risk").status_code == 401

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from trace_nexus.api.errors import UnauthorizedError
from trace_nexus.main import app
from trace_nexus.schemas.enums import Role
from trace_nexus.services import auth


@pytest.fixture
def anon(client: TestClient) -> TestClient:
    """The app with the test database but no Authorization header."""
    return TestClient(app)


def test_login_returns_a_token_that_opens_the_api(anon: TestClient) -> None:
    response = anon.post("/api/auth/login", json={"username": "viewer", "password": "viewer-pw"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "username", "role", "expires_at"}
    assert (body["token_type"], body["username"], body["role"]) == ("bearer", "viewer", "viewer")
    assert body["expires_at"].endswith("Z")
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert anon.get("/api/alerts", headers=headers).status_code == 200


@pytest.mark.parametrize(
    ("username", "password"), [("analyst", "wrong"), ("nobody", "analyst-pw"), ("analyst", "")]
)
def test_bad_credentials(anon: TestClient, username: str, password: str) -> None:
    response = anon.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


@pytest.mark.parametrize("path", ["/api/alerts", "/api/transactions", "/api/dashboard/summary"])
def test_every_api_endpoint_needs_a_token(anon: TestClient, path: str) -> None:
    response = anon.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_health_stays_open(anon: TestClient) -> None:
    assert anon.get("/health").status_code != 401


def test_tampered_and_expired_tokens_are_refused(anon: TestClient) -> None:
    token, _ = auth.issue_token("viewer", Role.VIEWER)
    signature = token.split(".")[1]
    forged, _ = auth.issue_token("analyst", Role.ANALYST)
    expired, _ = auth.issue_token(
        "analyst", Role.ANALYST, now=datetime.now(UTC) - timedelta(days=2)
    )
    for bad in (f"{forged.split('.')[0]}.{signature}", expired, "garbage", ""):
        response = anon.get("/api/alerts", headers={"Authorization": f"Bearer {bad}"})
        assert response.status_code == 401, bad


def test_a_non_ascii_token_is_refused_not_a_crash() -> None:
    with pytest.raises(UnauthorizedError):
        auth.verify_token("e30.é")

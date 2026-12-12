from fastapi.testclient import TestClient

ORIGIN = "http://localhost:5173"


def test_preflight_from_an_allowed_origin_is_answered(client: TestClient) -> None:
    response = client.options(
        "/api/alerts",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN


def test_get_from_an_allowed_origin_carries_the_header(client: TestClient) -> None:
    response = client.get("/api/alerts", headers={"Origin": ORIGIN})
    assert response.headers["access-control-allow-origin"] == ORIGIN


def test_other_origins_get_no_header(client: TestClient) -> None:
    response = client.get("/api/alerts", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers

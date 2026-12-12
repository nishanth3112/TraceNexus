from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

from trace_nexus.api.errors import NotFoundError, install_error_handlers


def make_app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/items")
    def items(limit: int = Query(50, le=200)) -> dict[str, int]:
        return {"limit": limit}

    @app.get("/missing")
    def missing() -> None:
        raise NotFoundError("Transaction not found")

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret connection string")

    return app


client = TestClient(make_app(), raise_server_exceptions=False)


def test_validation_errors_use_the_contract_envelope() -> None:
    response = client.get("/items?limit=500")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "limit" in error["message"]
    assert "detail" not in response.json()


def test_service_not_found_maps_to_404() -> None:
    response = client.get("/missing")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Transaction not found"}}


def test_unknown_route_is_not_found_envelope() -> None:
    response = client.get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_unexpected_errors_hide_details() -> None:
    response = client.get("/boom")
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Internal server error"}
    }


def test_wrong_method_is_method_not_allowed() -> None:
    response = client.post("/items")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"

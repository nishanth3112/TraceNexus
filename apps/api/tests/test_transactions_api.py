from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trace_nexus.db.models import Alert, Transaction

T0 = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)
ALICE = "0x" + "a1" * 20
BOB = "0x" + "b2" * 20
CAROL = "0x" + "c3" * 20
CONTRACT_KEYS = {
    "id", "tx_hash", "log_index", "block_number", "block_time", "from_address", "to_address",
    "token", "value", "decimals", "value_usd", "alert_id",
}  # fmt: skip


def add_tx(db: Session, n: int, **overrides: Any) -> Transaction:
    fields: dict[str, Any] = {
        "tx_hash": f"0x{n:064x}", "log_index": None, "block_number": 23950000 + n,
        "block_time": T0 + timedelta(seconds=12 * n), "from_address": ALICE, "to_address": BOB,
        "token": "ETH", "value": Decimal(10**18), "decimals": 18, "value_usd": 3000.0,
    }  # fmt: skip
    tx = Transaction(**(fields | overrides))
    db.add(tx)
    db.flush()
    return tx


@pytest.fixture
def seeded(db: Session) -> dict[str, Transaction]:
    txs = {
        "eth_small": add_tx(db, 1, value_usd=50.0),
        "usdt_big": add_tx(db, 2, token="USDT", log_index=7, decimals=6,
                           value=Decimal(250_000_000_000), value_usd=250_000.0, to_address=CAROL),
        "eth_flagged": add_tx(db, 3, from_address=CAROL, value_usd=None),
        "usdc": add_tx(db, 4, token="USDC", log_index=1, decimals=6, value=Decimal(5_000_000),
                       value_usd=5.0),
    }  # fmt: skip
    alert = Alert(transaction_id=txs["eth_flagged"].id, address=CAROL,
                  reasons=["scam_counterparty"], value_usd=None, list_hits=[])  # fmt: skip
    db.add(alert)
    db.flush()
    return txs


def hashes(response: Any) -> list[str]:
    return [item["tx_hash"] for item in response.json()["items"]]


def test_list_is_newest_first_in_the_contract_shape(
    client: TestClient, seeded: dict[str, Transaction]
) -> None:
    body = client.get("/api/transactions").json()
    assert set(body) == {"items", "next_cursor"}
    assert body["next_cursor"] is None
    assert [i["block_number"] for i in body["items"]] == [23950004, 23950003, 23950002, 23950001]
    usdt = body["items"][2]
    assert set(usdt) == CONTRACT_KEYS
    assert usdt["value"] == "250000000000"
    assert usdt["log_index"] == 7
    assert usdt["block_time"] == "2026-12-10T14:00:24Z"
    assert usdt["alert_id"] is None
    assert body["items"][1]["alert_id"] is not None


def test_cursor_pages_through_without_gaps_or_repeats(
    client: TestClient, seeded: dict[str, Transaction]
) -> None:
    first = client.get("/api/transactions?limit=3").json()
    assert len(first["items"]) == 3 and first["next_cursor"]
    second = client.get(f"/api/transactions?limit=3&cursor={first['next_cursor']}").json()
    assert second["next_cursor"] is None
    numbers = [i["block_number"] for i in first["items"] + second["items"]]
    assert numbers == [23950004, 23950003, 23950002, 23950001]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("token=USDT", ["usdt_big"]),
        (f"address={CAROL}", ["eth_flagged", "usdt_big"]),  # either side
        (f"address={CAROL.upper().replace('0X', '0x')}", ["eth_flagged", "usdt_big"]),
        ("flagged=true", ["eth_flagged"]),
        ("flagged=false", ["usdc", "usdt_big", "eth_small"]),
        ("min_usd=1000", ["usdt_big"]),  # null value_usd never matches
        ("token=ETH&min_usd=10", ["eth_small"]),
    ],
)
def test_filters(
    client: TestClient, seeded: dict[str, Transaction], query: str, expected: list[str]
) -> None:
    response = client.get(f"/api/transactions?{query}")
    assert response.status_code == 200
    assert hashes(response) == [seeded[name].tx_hash for name in expected]


@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=201", "token=DAI", "address=0x123", "cursor=not-a-cursor", "min_usd=-1"],
)
def test_bad_query_parameters_are_validation_errors(client: TestClient, query: str) -> None:
    response = client.get(f"/api/transactions?{query}")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_get_one_transaction(client: TestClient, seeded: dict[str, Transaction]) -> None:
    tx = seeded["usdt_big"]
    body = client.get(f"/api/transactions/{tx.id}").json()
    assert set(body) == CONTRACT_KEYS
    assert body["id"] == str(tx.id)
    assert body["token"] == "USDT"


def test_unknown_transaction_is_404(client: TestClient) -> None:
    response = client.get("/api/transactions/6b1d6a43-2f7e-4f0e-9b7a-1f4f3c2d9e10")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_malformed_transaction_id_is_422(client: TestClient) -> None:
    assert client.get("/api/transactions/nope").status_code == 422

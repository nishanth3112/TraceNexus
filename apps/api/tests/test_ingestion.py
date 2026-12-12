import json
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trace_nexus.clients import etherscan
from trace_nexus.clients.etherscan import EtherscanError
from trace_nexus.db.models import Alert, IngestionState, Transaction
from trace_nexus.schemas.enums import ListName
from trace_nexus.schemas.shared import ListHit
from trace_nexus.services import ingestion, screening

FIXTURES = Path(__file__).parent / "fixtures" / "etherscan"
SANCTIONED = "0x7f367cc41522ce07553e823bf3be79a889debe1b"  # receiver of a 0.01 ETH tx in the block
SCAM = "0x1212121212121212121212121212121212121212"  # sender of the 250,000 USDT log


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


def row(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "tx_hash": "0x" + "ab" * 32,
        "log_index": None,
        "block_number": 1,
        "block_time": datetime(2026, 12, 10, 14, 0, tzinfo=UTC),
        "from_address": "0x" + "11" * 20,
        "to_address": "0x" + "22" * 20,
        "token": "ETH",
        "value": 10**18,
        "decimals": 18,
        "value_usd": 3000.0,
    }
    return fields | overrides


@pytest.fixture
def listed(monkeypatch: pytest.MonkeyPatch) -> None:
    lists = {
        SANCTIONED: [
            ListHit(
                address=SANCTIONED,
                list=ListName.OFAC_SDN,
                label="Example SDN",
                list_date=date(2026, 12, 9),
            )
        ],
        SCAM: [
            ListHit(
                address=SCAM, list=ListName.SCAMSNIFFER, label=None, list_date=date(2026, 12, 9)
            )
        ],
    }
    monkeypatch.setattr(screening, "_labels_screen", lambda address: lists.get(address, []))


def test_normalize_block_keeps_native_transfers_only() -> None:
    rows = ingestion.normalize_block(fixture("block_latest.json")["result"], eth_usd=3000.0)
    assert [r["tx_hash"][:4] for r in rows] == ["0x11", "0x44"]  # skips zero-value and creation
    first = rows[0]
    assert first["from_address"] == "0x" + "aa" * 20  # lowercased
    assert first["log_index"] is None
    assert first["token"] == "ETH"
    assert first["value"] == 500 * 10**18
    assert first["value_usd"] == pytest.approx(1_500_000.0)
    assert first["block_number"] == 23950194
    assert first["block_time"].tzinfo is not None


def test_normalize_block_without_price_has_no_usd() -> None:
    rows = ingestion.normalize_block(fixture("block_latest.json")["result"], eth_usd=None)
    assert all(r["value_usd"] is None for r in rows)


def test_normalize_logs_decodes_transfer_events() -> None:
    rows = ingestion.normalize_logs(fixture("logs_usdt.json")["result"], "USDT")
    assert len(rows) == 2
    big, poison = rows
    assert big["from_address"] == SCAM
    assert big["to_address"] == "0x" + "34" * 20
    assert big["value"] == 250_000_000_000
    assert big["decimals"] == 6
    assert big["value_usd"] == pytest.approx(250_000.0)
    assert big["log_index"] == 112
    assert poison["value"] == 0  # zero-value transfers are kept: address-poisoning signal


def test_select_kept_keeps_listed_and_large_then_samples_the_rest() -> None:
    listed_row = row(tx_hash="0xlisted", value_usd=1.0)
    large = [row(tx_hash=f"0xbig{i}", value_usd=50_000.0) for i in range(3)]
    small = [row(tx_hash=f"0xsmall{i}", value_usd=5.0) for i in range(500)]
    kept = ingestion.select_kept(
        [listed_row, *large, *small], {("0xlisted", None)}, random.Random(1)
    )
    hashes = {r["tx_hash"] for r in kept}
    assert len(kept) == ingestion.KEEP_PER_TICK
    assert "0xlisted" in hashes
    assert {r["tx_hash"] for r in large} <= hashes


def test_select_kept_keeps_everything_large_even_past_the_target() -> None:
    large = [row(tx_hash=f"0xbig{i}", value_usd=20_000.0) for i in range(150)]
    assert len(ingestion.select_kept(large, set(), random.Random(1))) == 150


@pytest.mark.usefixtures("listed")
def test_process_batch_screens_everything_and_alerts_listed_transfers(db: Session) -> None:
    rows = [
        row(tx_hash="0xhit", to_address=SANCTIONED, value_usd=1.0),
        *[row(tx_hash=f"0xsmall{i}", value_usd=1.0) for i in range(300)],
    ]
    inserted, alerts = ingestion.process_batch(db, rows, random.Random(1))
    assert inserted == ingestion.KEEP_PER_TICK
    assert alerts == 1
    alert = db.scalars(select(Alert)).one()
    assert alert.address == SANCTIONED
    assert alert.reasons == ["sanctioned_counterparty"]
    assert alert.list_hits[0]["list"] == "ofac_sdn"
    assert alert.risk_score is None and alert.risk_band is None
    assert alert.transaction.tx_hash == "0xhit"


@pytest.mark.usefixtures("listed")
def test_process_batch_is_idempotent(db: Session) -> None:
    rows = [row(tx_hash="0xhit", to_address=SANCTIONED)]
    ingestion.process_batch(db, rows, random.Random(1))
    assert ingestion.process_batch(db, rows, random.Random(1)) == (0, 0)
    assert db.scalar(select(func.count()).select_from(Alert)) == 1


@pytest.mark.usefixtures("listed")
def test_alert_prefers_the_sanctioned_side_and_lists_every_reason(db: Session) -> None:
    rows = [row(tx_hash="0xboth", from_address=SCAM, to_address=SANCTIONED)]
    ingestion.process_batch(db, rows, random.Random(1))
    alert = db.scalars(select(Alert)).one()
    assert alert.address == SANCTIONED
    assert alert.reasons == ["sanctioned_counterparty", "scam_counterparty"]


@pytest.mark.usefixtures("listed")
def test_prune_drops_old_unalerted_rows_only(db: Session) -> None:
    now = datetime(2026, 12, 12, tzinfo=UTC)
    old = now - timedelta(hours=49)
    ingestion.process_batch(
        db,
        [
            row(tx_hash="0xold", block_time=old),
            row(tx_hash="0xoldhit", block_time=old, to_address=SANCTIONED),
            row(tx_hash="0xnew", block_time=now - timedelta(hours=1)),
        ],
        random.Random(1),
    )
    assert ingestion.prune(db, anchor=now) == 1
    assert set(db.scalars(select(Transaction.tx_hash))) == {"0xoldhit", "0xnew"}


def test_prune_anchor_is_the_newest_block_in_replay(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    newest = datetime(2026, 1, 1, tzinfo=UTC)
    ingestion.process_batch(db, [row(tx_hash="0xn", block_time=newest)], random.Random(1))
    monkeypatch.setattr(ingestion.settings, "ingestion_mode", "replay")
    assert ingestion.prune_anchor(db) == newest
    monkeypatch.setattr(ingestion.settings, "ingestion_mode", "live")
    assert ingestion.prune_anchor(db) > newest


@pytest.fixture
def fake_etherscan(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    calls: dict[str, list[Any]] = {"blocks": [], "logs": []}
    head = fixture("block_latest.json")["result"]

    def get_block(number: int | None = None) -> dict:
        calls["blocks"].append(number)
        return head if number is None else head | {"number": hex(number), "transactions": []}

    def get_token_transfers(contract: str, start_block: int) -> list[dict]:
        calls["logs"].append((contract, start_block))
        if contract == ingestion.TOKENS["USDC"][0]:
            raise EtherscanError("Max calls per sec rate limit reached")
        return fixture("logs_usdt.json")["result"]

    monkeypatch.setattr(etherscan, "get_block", get_block)
    monkeypatch.setattr(etherscan, "get_token_transfers", get_token_transfers)
    monkeypatch.setattr(etherscan, "get", lambda params, cached=True: {"ethusd": "3000.00"})
    return calls


@pytest.mark.usefixtures("listed")
def test_live_tick_ingests_records_state_and_isolates_failures(
    db: Session, fake_etherscan: dict[str, list[Any]]
) -> None:
    result = ingestion.run_tick(db, rng=random.Random(1))
    assert result.fetched == 4  # 2 ETH transfers + 2 USDT transfers; USDC failed
    assert result.alerts == 2  # sanctioned ETH receiver and scam USDT sender
    eth = db.get(IngestionState, "eth")
    usdc = db.get(IngestionState, "usdc")
    assert eth is not None and eth.last_block == 23950194 and eth.last_error is None
    assert usdc is not None and "rate limit" in (usdc.last_error or "")
    assert usdc.last_run_at is None


@pytest.mark.usefixtures("listed")
def test_next_tick_resumes_after_the_last_block_and_caps_catch_up(
    db: Session, fake_etherscan: dict[str, list[Any]]
) -> None:
    db.add(IngestionState(source="eth", last_block=23950194 - 100))
    db.add(IngestionState(source="usdt", last_block=23950190))
    db.flush()
    ingestion.run_tick(db, rng=random.Random(1))
    fetched_numbers = [n for n in fake_etherscan["blocks"] if n is not None]
    assert len(fetched_numbers) == ingestion.MAX_BLOCKS_PER_TICK - 1  # plus the head itself
    assert (ingestion.TOKENS["USDT"][0], 23950191) in fake_etherscan["logs"]


def test_replay_tick_reads_the_cache_without_network(
    db: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, listed: None
) -> None:
    monkeypatch.setattr(etherscan.settings, "raw_data_dir", tmp_path)
    block_params = {
        "module": "proxy",
        "action": "eth_getBlockByNumber",
        "tag": "0x16d7372",
        "boolean": "true",
    }
    etherscan._save(etherscan._cache_path(block_params), block_params, fixture("block_latest.json"))
    monkeypatch.setattr(etherscan.settings, "ingestion_mode", "replay")
    monkeypatch.setattr(etherscan, "_fetch", lambda params: pytest.fail("network call"))
    monkeypatch.setattr(ingestion, "_replayed_until", 0.0)

    first = ingestion.run_tick(db, rng=random.Random(1))
    assert first.fetched == 2 and first.alerts == 1
    assert ingestion.run_tick(db, rng=random.Random(1)).fetched == 0  # nothing new to replay

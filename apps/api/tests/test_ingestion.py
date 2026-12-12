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
from trace_nexus.schemas.enums import ListName, RiskBand
from trace_nexus.schemas.shared import AddressRisk, ListHit
from trace_nexus.services import ingestion, scoring, screening

FIXTURES = Path(__file__).parent / "fixtures" / "etherscan"
SANCTIONED = "0x5eaca2fb730db69793928007fd9d49cbc8a6bd75"  # receiver of an ETH tx in the block
SCAM = "0x8f8d1206d1bce12ff892731f8a140ed18b93884e"  # sender of the first USDT log
RISKY = "0x" + "99" * 20  # unlisted, but the model scores it high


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


@pytest.fixture(autouse=True)
def scoring_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """By default scoring fails like an Etherscan outage, so ingestion tests make no calls."""

    def down(address: str) -> AddressRisk:
        raise EtherscanError("Etherscan request failed: ConnectError")

    monkeypatch.setattr(scoring, "score_address", down)


def risk(address: str, score: float) -> AddressRisk:
    band = RiskBand.HIGH if score >= 0.8 else RiskBand.LOW
    return AddressRisk(
        address=address, score=score, band=band, top_factors=[], list_hits=[],
        model_version="lgbm-test", scored_at=datetime(2026, 12, 10, tzinfo=UTC),
    )  # fmt: skip


@pytest.fixture
def scores(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every address scores low except RISKY. Returns the addresses scored, in order."""
    scored: list[str] = []

    def score(address: str) -> AddressRisk:
        scored.append(address)
        return risk(address, 0.93 if address == RISKY else 0.1)

    monkeypatch.setattr(scoring, "score_address", score)
    return scored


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
    # Real block, trimmed to 4 txs: a zero-value call, two value transfers, a contract creation.
    rows = ingestion.normalize_block(fixture("block_latest.json")["result"], eth_usd=3000.0)
    assert [r["tx_hash"][:10] for r in rows] == ["0xc14ad1c0", "0xaa8c238e"]
    first = rows[0]
    assert first["from_address"] == "0xf30ba13e4b04ce5dc4d254ae5fa95477800f0eb0"
    assert first["log_index"] is None
    assert first["token"] == "ETH"
    assert first["value"] == 126_436_308_800_000_000
    assert first["value_usd"] == pytest.approx(379.3089264)
    assert first["block_number"] == 26611691
    assert first["block_time"].tzinfo is not None


def test_normalize_block_without_price_has_no_usd() -> None:
    rows = ingestion.normalize_block(fixture("block_latest.json")["result"], eth_usd=None)
    assert all(r["value_usd"] is None for r in rows)


def test_normalize_logs_decodes_transfer_events() -> None:
    rows = ingestion.normalize_logs(fixture("logs_usdt.json")["result"], "USDT")
    assert len(rows) == 5
    first = rows[0]
    assert first["from_address"] == SCAM
    assert first["to_address"] == "0xc22912c8131dc2f58057b21a29177436d8b50d34"
    assert first["value"] == 19_320_000
    assert first["decimals"] == 6
    assert first["value_usd"] == pytest.approx(19.32)
    assert first["log_index"] == 7
    assert first["block_number"] == 26611676
    assert rows[3]["log_index"] == 0  # Etherscan sends logIndex "0x" for zero
    assert rows[4]["value"] == 0  # zero-value transfers are kept: address-poisoning signal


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


def test_select_kept_keeps_large_eth_by_amount_when_the_price_is_missing() -> None:
    big = row(tx_hash="0xbig", value=ingestion.KEEP_ABOVE_WEI, value_usd=None)
    small = [row(tx_hash=f"0xsmall{i}", value_usd=None) for i in range(500)]
    kept = ingestion.select_kept([big, *small], set(), random.Random(1))
    assert "0xbig" in {r["tx_hash"] for r in kept}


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
def test_new_alerts_get_the_ml_score_of_their_address(db: Session, scores: list[str]) -> None:
    ingestion.process_batch(db, [row(tx_hash="0xhit", to_address=SANCTIONED)], random.Random(1))
    alert = db.scalars(select(Alert)).one()
    assert (alert.risk_score, alert.risk_band) == (0.1, "low")
    assert alert.address_risk is not None and alert.address_risk["address"] == SANCTIONED
    assert scores == [SANCTIONED]  # the listed transfer isn't scored a second time


@pytest.mark.usefixtures("listed")
def test_the_largest_unlisted_transfers_are_scored_and_high_ones_alerted(
    db: Session, scores: list[str]
) -> None:
    rows = [
        row(tx_hash="0xrisky", to_address=RISKY, value_usd=50_000.0),
        *[row(tx_hash=f"0xbig{i}", value_usd=20_000.0 - i) for i in range(15)],
        row(tx_hash="0xtiny", to_address="0x" + "33" * 20, value_usd=1.0),
    ]
    inserted, alerts = ingestion.process_batch(db, rows, random.Random(1))
    assert len(scores) == ingestion.ML_SCORED_PER_TICK and scores[0] == RISKY
    assert "0x" + "33" * 20 not in scores  # only the largest are scored
    assert alerts == 1
    alert = db.scalars(select(Alert)).one()
    assert (alert.address, alert.reasons, alert.list_hits) == (RISKY, ["ml_high_risk"], [])
    assert (alert.risk_score, alert.risk_band) == (0.93, "high")
    assert alert.transaction.tx_hash == "0xrisky"


@pytest.mark.usefixtures("listed")
def test_a_scoring_outage_leaves_alerts_unscored_but_kept(db: Session) -> None:
    rows = [row(tx_hash="0xhit", to_address=SANCTIONED), row(tx_hash="0xbig", value_usd=20_000.0)]
    assert ingestion.process_batch(db, rows, random.Random(1)) == (2, 1)
    assert db.scalars(select(Alert)).one().risk_score is None


@pytest.mark.usefixtures("listed")
def test_a_scoring_bug_leaves_alerts_unscored_instead_of_stalling_ingestion(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def odd_record(address: str) -> AddressRisk:
        raise KeyError("timeStamp")  # e.g. an Etherscan record missing a field

    monkeypatch.setattr(scoring, "score_address", odd_record)
    rows = [row(tx_hash="0xhit", to_address=SANCTIONED), row(tx_hash="0xbig", value_usd=20_000.0)]
    assert ingestion.process_batch(db, rows, random.Random(1)) == (2, 1)
    assert db.scalars(select(Alert)).one().risk_score is None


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
    assert result.fetched == 7  # 2 ETH transfers + 5 USDT transfers; USDC failed
    assert result.alerts == 2  # sanctioned ETH receiver and scam USDT sender
    eth = db.get(IngestionState, "eth")
    usdc = db.get(IngestionState, "usdc")
    assert eth is not None and eth.last_block == 26611691 and eth.last_error is None
    assert usdc is not None and "rate limit" in (usdc.last_error or "")
    assert usdc.last_run_at is None


@pytest.mark.usefixtures("listed")
def test_next_tick_resumes_after_the_last_block_and_caps_catch_up(
    db: Session, fake_etherscan: dict[str, list[Any]]
) -> None:
    db.add(IngestionState(source="eth", last_block=26611691 - 100))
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


@pytest.mark.usefixtures("listed")
def test_a_malformed_response_fails_only_its_source(
    db: Session, fake_etherscan: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = fixture("logs_usdt.json")["result"][:1]
    broken[0] = broken[0] | {"blockNumber": "not-hex"}
    monkeypatch.setattr(etherscan, "get_token_transfers", lambda contract, start: broken)
    result = ingestion.run_tick(db, rng=random.Random(1))
    assert result.fetched == 2  # the ETH transfers still land
    usdt = db.get(IngestionState, "usdt")
    assert usdt is not None and "ValueError" in (usdt.last_error or "")


def test_full_pages_are_followed_and_the_last_block_refetched(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    template = fixture("logs_usdt.json")["result"][0]
    start = 26611676

    def page(first_block: int, count: int) -> list[dict]:
        return [
            template | {"transactionHash": f"0x{first_block:08x}{i:056x}", "logIndex": hex(i),
                        "blockNumber": hex(first_block + i // 250)}
            for i in range(count)
        ]  # fmt: skip

    pages = [page(start, 1000), page(start + 3, 10)]  # 4 blocks, then the rest of the last one
    starts: list[int] = []

    def get_token_transfers(contract: str, start_block: int) -> list[dict]:
        starts.append(start_block)
        return pages.pop(0)

    monkeypatch.setattr(etherscan, "get_token_transfers", get_token_transfers)
    state = IngestionState(source="usdt", last_block=start - 1)
    rows = ingestion._fetch_token(state, "USDT", head=start + 3)
    assert starts == [start, start + 3]  # the partial last block is fetched again
    assert len(rows) == 1010
    assert state.last_block == start + 3


def test_token_logs_behind_the_eth_head_are_not_skipped(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    logs = fixture("logs_usdt.json")["result"]
    newest = max(int(log["blockNumber"], 16) for log in logs)
    monkeypatch.setattr(etherscan, "get_token_transfers", lambda contract, start: logs)
    state = IngestionState(source="usdt", last_block=newest - 3)
    ingestion._fetch_token(state, "USDT", head=newest + 2)  # the log index lags the proxy head
    assert state.last_block == newest  # next tick starts at newest + 1, not head + 1


@pytest.mark.usefixtures("listed")
def test_a_disk_error_fails_only_its_source(
    db: Session, fake_etherscan: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    def disk_full(contract: str, start: int) -> list[dict]:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(etherscan, "get_token_transfers", disk_full)
    result = ingestion.run_tick(db, rng=random.Random(1))
    assert result.fetched == 2  # the ETH transfers still land
    usdt = db.get(IngestionState, "usdt")
    assert usdt is not None and "OSError" in (usdt.last_error or "")


@pytest.mark.usefixtures("listed")
def test_live_tick_prunes_cache_files_older_than_the_window(
    db: Session, fake_etherscan: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    cutoffs: list[float] = []
    monkeypatch.setattr(etherscan, "prune_cache", lambda older_than: cutoffs.append(older_than))
    ingestion.run_tick(db, rng=random.Random(1))
    expected = datetime.now(UTC).timestamp() - ingestion.WINDOW.total_seconds()
    assert cutoffs == [pytest.approx(expected, abs=60)]


def test_replay_progress_moves_only_after_the_commit(
    db: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, listed: None
) -> None:
    monkeypatch.setattr(etherscan.settings, "raw_data_dir", tmp_path)
    params = {"module": "proxy", "action": "eth_getBlockByNumber", "tag": "0x1", "boolean": "true"}
    etherscan._save(etherscan._cache_path(params), params, fixture("block_latest.json"))
    monkeypatch.setattr(etherscan.settings, "ingestion_mode", "replay")
    monkeypatch.setattr(ingestion, "_replayed_until", 0.0)

    def failed_commit() -> None:
        raise RuntimeError("database went away")

    monkeypatch.setattr(db, "commit", failed_commit)
    with pytest.raises(RuntimeError):
        ingestion.run_tick(db, rng=random.Random(1))
    assert ingestion._replayed_until == 0.0  # the next tick replays these files again

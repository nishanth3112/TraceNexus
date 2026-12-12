"""Ingestion: fetch new ETH, USDT and USDC transfers, screen every one, keep about 100 a minute,
alert on listed addresses, and prune unalerted transfers older than the 48-hour window.
"""

import asyncio
import logging
import random
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from trace_nexus.clients import etherscan
from trace_nexus.clients.etherscan import EtherscanError
from trace_nexus.config import settings
from trace_nexus.db.models import Alert, IngestionState, Transaction
from trace_nexus.db.session import SessionLocal
from trace_nexus.schemas.enums import AlertReason, ListName, RiskBand
from trace_nexus.schemas.shared import AddressRisk, ListHit
from trace_nexus.services import scoring, screening

logger = logging.getLogger(__name__)

TOKENS = {  # symbol -> (contract, decimals)
    "USDT": ("0xdac17f958d2ee523a2206206994597c13d831ec7", 6),
    "USDC": ("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", 6),
}
PRICE_PARAMS = {"module": "stats", "action": "ethprice"}
KEEP_PER_TICK = 100
KEEP_ABOVE_USD = 10_000.0
KEEP_ABOVE_WEI = 5 * 10**18  # 5 ETH: the large-transfer test when the ETH price is missing
WINDOW = timedelta(hours=48)
MAX_BLOCKS_PER_TICK = 10  # about 5 new blocks a minute; the rest is catch-up after a restart
MAX_LOG_PAGES_PER_TICK = 3
ML_SCORED_PER_TICK = 10  # unlisted transfers scored per tick; a cache miss costs 2 Etherscan calls
REASON_BY_LIST = {
    ListName.OFAC_SDN: AlertReason.SANCTIONED_COUNTERPARTY,
    ListName.SCAMSNIFFER: AlertReason.SCAM_COUNTERPARTY,
}

Row = dict[str, Any]  # Transaction column values
Key = tuple[str, int | None]  # (tx_hash, log_index)

_replayed_until = 0.0  # mtime of the newest cached response this process has replayed


@dataclass
class TickResult:
    fetched: int = 0
    inserted: int = 0
    alerts: int = 0
    pruned: int = 0


def _key(row: Row) -> Key:
    return row["tx_hash"], row["log_index"]


def _hex(value: str) -> int:
    """Etherscan hex quantity; it sends "0x" (no digits) for zero, e.g. logIndex 0."""
    return int(value, 16) if value not in ("", "0x") else 0


def _usd(value: int, decimals: int, price: float | None) -> float | None:
    return None if price is None else value / 10**decimals * price


# --- Normalizing Etherscan responses into transaction rows ---------------------------------


def normalize_block(block: dict[str, Any], eth_usd: float | None) -> list[Row]:
    """Native ETH transfers in a block: value > 0 and a recipient (no contract creations)."""
    number = _hex(block["number"])
    block_time = datetime.fromtimestamp(_hex(block["timestamp"]), UTC)
    rows = []
    for tx in block["transactions"]:
        value = _hex(tx["value"])
        if value == 0 or not tx["to"]:
            continue
        rows.append({
            "tx_hash": tx["hash"].lower(), "log_index": None, "block_number": number,
            "block_time": block_time, "from_address": tx["from"].lower(),
            "to_address": tx["to"].lower(), "token": "ETH", "value": value, "decimals": 18,
            "value_usd": _usd(value, 18, eth_usd),
        })  # fmt: skip
    return rows


def normalize_logs(logs: list[dict[str, Any]], token: str) -> list[Row]:
    """ERC-20 Transfer logs. Zero-value transfers stay: they signal address poisoning."""
    decimals = TOKENS[token][1]
    rows = []
    for log in logs:
        if len(log["topics"]) < 3:
            continue
        value = _hex(log["data"])
        rows.append({
            "tx_hash": log["transactionHash"].lower(), "log_index": _hex(log["logIndex"]),
            "block_number": _hex(log["blockNumber"]),
            "block_time": datetime.fromtimestamp(_hex(log["timeStamp"]), UTC),
            "from_address": "0x" + log["topics"][1][-40:].lower(),
            "to_address": "0x" + log["topics"][2][-40:].lower(),
            "token": token, "value": value, "decimals": decimals,
            "value_usd": _usd(value, decimals, 1.0),  # stablecoins at $1: approximate
        })  # fmt: skip
    return rows


# --- Screening, sampling, saving ----------------------------------------------------------


def _screen(rows: list[Row]) -> dict[Key, list[ListHit]]:
    hits = {}
    for row in rows:
        found = screening.screen(row["from_address"]) + screening.screen(row["to_address"])
        if found:
            hits[_key(row)] = found
    return hits


def _is_large(row: Row) -> bool:
    if row["value_usd"] is None and row["token"] == "ETH":
        return row["value"] >= KEEP_ABOVE_WEI
    return (row["value_usd"] or 0) >= KEEP_ABOVE_USD


def select_kept(rows: list[Row], listed: set[Key], rng: random.Random) -> list[Row]:
    """Every listed transfer, every large one (KEEP_ABOVE_USD, or KEEP_ABOVE_WEI for ETH
    without a price), then a random sample of the rest up to KEEP_PER_TICK in total."""
    rest = [r for r in rows if _key(r) not in listed]
    large = [r for r in rest if _is_large(r)]
    small = [r for r in rest if not _is_large(r)]
    kept = [r for r in rows if _key(r) in listed] + large
    room = max(0, KEEP_PER_TICK - len(kept))
    return kept + rng.sample(small, min(room, len(small)))


def _flagged_address(row: Row, hits: list[ListHit]) -> str:
    """The sanctioned side first, then the scam side; the receiver on a tie."""
    for list_name in (ListName.OFAC_SDN, ListName.SCAMSNIFFER):
        for address in (row["to_address"], row["from_address"]):
            if any(h.address == address and h.list == list_name for h in hits):
                return address
    return row["to_address"]


def _make_alert(transaction_id: Any, row: Row, hits: list[ListHit]) -> Alert:
    reasons = {REASON_BY_LIST[h.list] for h in hits}
    return Alert(
        transaction_id=transaction_id,
        address=_flagged_address(row, hits),
        reasons=[r.value for r in AlertReason if r in reasons],
        value_usd=row["value_usd"],
        list_hits=[h.model_dump(mode="json") for h in hits],
    )


def _risk(address: str) -> AddressRisk | None:
    """The address's ML risk, or None if scoring fails for any reason: the alert then stays
    unscored. Anything raised here would roll back the tick and fail it again on every retry."""
    try:
        return scoring.score_address(address)
    except EtherscanError as exc:
        logger.warning("Could not score %s: %s", address, exc)
    except Exception:
        logger.exception("Scoring %s failed", address)
    return None


def _set_risk(alert: Alert, risk: AddressRisk) -> None:
    alert.risk_score, alert.risk_band = risk.score, risk.band
    alert.address_risk = risk.model_dump(mode="json")


def _score(db: Session, new: list[tuple[Any, Row]], alerts: list[Alert]) -> list[Alert]:
    """Scores each new alert's address, then the receivers of the largest new unlisted transfers.
    A high score there opens an ml_high_risk alert, which is returned."""
    for alert in alerts:
        if risk := _risk(alert.address):
            _set_risk(alert, risk)
    alerted = {alert.transaction_id for alert in alerts}
    unlisted = sorted(
        (item for item in new if item[0] not in alerted),
        key=lambda item: item[1]["value_usd"] or 0.0,
        reverse=True,
    )
    flagged = []
    for transaction_id, row in unlisted[:ML_SCORED_PER_TICK]:
        risk = _risk(row["to_address"])
        if risk and risk.band == RiskBand.HIGH:
            alert = Alert(
                transaction_id=transaction_id,
                address=row["to_address"],
                reasons=[AlertReason.ML_HIGH_RISK.value],
                value_usd=row["value_usd"],
                list_hits=[],
            )
            _set_risk(alert, risk)
            flagged.append(alert)
    db.add_all(flagged)
    db.flush()
    return flagged


def process_batch(db: Session, rows: list[Row], rng: random.Random) -> tuple[int, int]:
    """Screen every row, keep a sample, insert new ones, and alert on listed transfers.
    Returns (rows inserted, alerts created). Rows already stored are skipped."""
    rows = list({_key(r): r for r in rows}.values())
    hits = _screen(rows)
    kept = select_kept(rows, set(hits), rng)
    if not kept:
        return 0, 0
    stmt = (
        insert(Transaction)
        .values(kept)
        .on_conflict_do_nothing(index_elements=["tx_hash", "log_index"])
        .returning(Transaction.id, Transaction.tx_hash, Transaction.log_index)
    )
    inserted = db.execute(stmt).all()
    by_key = {_key(r): r for r in kept}
    new = [(tx_id, by_key[(tx_hash, log_index)]) for tx_id, tx_hash, log_index in inserted]
    alerts = [_make_alert(tx_id, r, hits[_key(r)]) for tx_id, r in new if _key(r) in hits]
    db.add_all(alerts)
    db.flush()
    alerts += _score(db, new, alerts)
    return len(inserted), len(alerts)


def prune_anchor(db: Session) -> datetime:
    """Now in live mode; the newest stored block in replay, so replayed data isn't pruned."""
    if settings.ingestion_mode == "replay":
        newest = db.scalar(select(func.max(Transaction.block_time)))
        if newest is not None:
            return newest
    return datetime.now(UTC)


def prune(db: Session, anchor: datetime) -> int:
    """Delete transfers older than the window, except those with an alert (kept forever)."""
    has_alert = select(Alert.id).where(Alert.transaction_id == Transaction.id).exists()
    stmt = delete(Transaction).where(Transaction.block_time < anchor - WINDOW, ~has_alert)
    return db.execute(stmt).rowcount


# --- Live fetching --------------------------------------------------------------------------


def _state(db: Session, source: str) -> IngestionState:
    state = db.get(IngestionState, source)
    if state is None:
        state = IngestionState(source=source)
        db.add(state)
    return state


def _eth_price() -> float | None:
    try:
        return float(etherscan.get(PRICE_PARAMS, cached=False)["ethusd"])
    except (EtherscanError, KeyError, ValueError):
        logger.warning("ETH price unavailable; ETH value_usd is null this tick")
        return None


def _fetch_eth(state: IngestionState, eth_usd: float | None) -> tuple[list[Row], int]:
    latest = etherscan.get_block()
    head = _hex(latest["number"])
    start = head
    if state.last_block is not None:
        start = max(state.last_block + 1, head - MAX_BLOCKS_PER_TICK + 1)
    rows: list[Row] = []
    for number in range(start, head + 1):
        block = latest if number == head else etherscan.get_block(number)
        rows += normalize_block(block, eth_usd)
    state.last_block = head
    return rows, head


def _fetch_token(state: IngestionState, token: str, head: int | None) -> list[Row]:
    if state.last_block is None and head is None:
        raise EtherscanError("No chain head yet to start from")
    # The ETH head only seeds a new source; after that, follow the log index itself, which
    # can lag the proxy head by a block or two.
    start = head if state.last_block is None else state.last_block + 1
    rows: list[Row] = []
    for _ in range(MAX_LOG_PAGES_PER_TICK):
        logs = etherscan.get_token_transfers(TOKENS[token][0], start)
        rows += normalize_logs(logs, token)
        newest = max((r["block_number"] for r in rows), default=start - 1)
        if len(logs) < etherscan.MAX_RECORDS:  # caught up
            state.last_block = max(newest, start - 1)
            return rows
        start = newest if newest > start else start + 1  # newest block may be partial: refetch
    state.last_block = start - 1  # still behind; continue next tick
    return rows


def _run_source(db: Session, source: str, fetch: Callable[[IngestionState], Any]) -> Any:
    """Fetch one source; a failure is recorded on its state and doesn't stop the others."""
    state = _state(db, source)
    try:
        result = fetch(state)
    # API errors, an unexpected response shape, or the disk (e.g. full) while caching it.
    except (EtherscanError, KeyError, TypeError, ValueError, OSError) as exc:
        state.last_error = f"{exc.__class__.__name__}: {exc}"[:500]
        logger.warning("Ingestion of %s failed: %s", source, exc)
        return None
    state.last_error = None
    state.last_run_at = datetime.now(UTC)
    return result


def _prune_cache() -> None:
    """Drop cached responses older than the window; replay never needs more than that."""
    try:
        etherscan.prune_cache(older_than=(datetime.now(UTC) - WINDOW).timestamp())
    except OSError as exc:
        logger.warning("Pruning the Etherscan cache failed: %s", exc)


def _live_batches(db: Session) -> Iterable[list[Row]]:
    _prune_cache()
    eth_usd = _eth_price()
    eth = _run_source(db, "eth", lambda state: _fetch_eth(state, eth_usd))
    rows, head = eth if eth else ([], None)
    for token in TOKENS:
        fetched = _run_source(db, token.lower(), lambda s, t=token: _fetch_token(s, t, head))
        rows += fetched or []
    return [rows]


# --- Replay -----------------------------------------------------------------------------------


def _replay_rows(record: dict[str, Any], eth_usd: float | None) -> list[Row]:
    params, result = record["params"], record["response"].get("result")
    if not isinstance(result, dict | list) or params.get("tag") == "latest":
        return []  # "latest" is a copy of a block also saved under its own number
    if params.get("action") == "eth_getBlockByNumber":
        return normalize_block(result, eth_usd)
    if params.get("action") == "getLogs":
        token = next((t for t, (c, _) in TOKENS.items() if c == params.get("address")), None)
        return normalize_logs(result, token) if token else []
    return []


def _replay_batches(db: Session, progress: list[float]) -> Iterator[list[Row]]:
    """Cached responses this process hasn't replayed yet, one batch per recorded minute,
    read as they're needed. progress[0] ends at the newest file's mtime; run_tick stores it
    in _replayed_until only once the tick is committed."""
    try:
        eth_usd = float(etherscan.get(PRICE_PARAMS)["ethusd"])
    except (EtherscanError, KeyError, ValueError):
        eth_usd = None
    _state(db, "replay").last_run_at = datetime.now(UTC)
    minute, batch = None, []
    for mtime, record in etherscan.cached_records(newer_than=_replayed_until):
        if record["fetched_at"][:16] != minute and batch:
            yield batch
            batch = []
        minute = record["fetched_at"][:16]
        batch += _replay_rows(record, eth_usd)
        progress[0] = max(progress[0], mtime)
    if batch:
        yield batch


# --- One tick ---------------------------------------------------------------------------------


def run_tick(db: Session, rng: random.Random | None = None) -> TickResult:
    """One ingestion pass (live or replay, per INGESTION_MODE), committed as one unit."""
    global _replayed_until
    result = TickResult()
    replay = settings.ingestion_mode == "replay"
    progress = [_replayed_until]
    batches = _replay_batches(db, progress) if replay else _live_batches(db)
    for rows in batches:
        result.fetched += len({_key(r) for r in rows})
        inserted, alerts = process_batch(db, rows, rng or random.Random())
        result.inserted += inserted
        result.alerts += alerts
    result.pruned = prune(db, prune_anchor(db))
    db.commit()
    _replayed_until = progress[0]
    return result


# --- Running inside the API container ---------------------------------------------------------

LOCK_ID = 7_302_002  # Postgres advisory lock: one ingestion tick at a time across processes


def run_locked_tick(session_factory: Callable[[], Session]) -> TickResult | None:
    """Run one tick unless another worker or container holds the lock (then return None).
    The transaction-level lock is released when run_tick commits."""
    with session_factory() as db:
        if not db.scalar(select(func.pg_try_advisory_xact_lock(LOCK_ID))):
            return None
        return run_tick(db)


async def run_forever(interval: float = 60.0) -> None:
    """The API's background loop: a tick every `interval` seconds, in a worker thread
    because ingestion is sync. A failed tick is logged and the loop carries on."""
    while True:
        try:
            result = await asyncio.to_thread(run_locked_tick, SessionLocal)
            if result is not None:
                logger.info("Ingestion tick: %s", result)
        except Exception:
            logger.exception("Ingestion tick failed")
        await asyncio.sleep(interval)

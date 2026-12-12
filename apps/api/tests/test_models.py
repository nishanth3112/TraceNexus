from datetime import UTC, datetime
from decimal import Decimal

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trace_nexus.db.models import Alert, Base, Transaction


def make_transaction(**overrides: object) -> Transaction:
    fields: dict[str, object] = {
        "tx_hash": "0x" + "ab" * 32,
        "log_index": None,
        "block_number": 23950112,
        "block_time": datetime(2026, 12, 10, 14, 3, 11, tzinfo=UTC),
        "from_address": "0x" + "11" * 20,
        "to_address": "0x" + "22" * 20,
        "token": "ETH",
        "value": Decimal("1500000000000000000"),
        "decimals": 18,
        "value_usd": 4500.0,
    }
    return Transaction(**(fields | overrides))


def test_migrations_match_models(db: Session) -> None:
    context = MigrationContext.configure(db.connection())
    assert compare_metadata(context, Base.metadata) == []


def test_vector_extension_is_enabled(db: Session) -> None:
    assert db.scalar(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")) == 1


def test_wei_values_round_trip_without_precision_loss(db: Session) -> None:
    huge = Decimal("123456789012345678901234567890")
    db.add(make_transaction(value=huge))
    db.flush()
    assert db.scalar(text("SELECT value FROM transactions")) == huge


def test_same_native_eth_transfer_cannot_be_stored_twice(db: Session) -> None:
    db.add(make_transaction())
    db.flush()
    db.add(make_transaction())
    with pytest.raises(IntegrityError):
        db.flush()


def test_token_transfers_in_one_tx_are_distinct_by_log_index(db: Session) -> None:
    db.add_all(
        [
            make_transaction(token="USDT", log_index=1, decimals=6),
            make_transaction(token="USDT", log_index=2, decimals=6),
        ]
    )
    db.flush()


def test_unknown_token_is_rejected(db: Session) -> None:
    db.add(make_transaction(token="DAI"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_alert_risk_fields_are_nullable_until_scoring(db: Session) -> None:
    tx = make_transaction()
    db.add(tx)
    db.flush()
    alert = Alert(
        transaction_id=tx.id,
        address=tx.to_address,
        reasons=["sanctioned_counterparty"],
        value_usd=tx.value_usd,
        list_hits=[],
    )
    db.add(alert)
    db.flush()
    db.refresh(tx)
    assert alert.risk_score is None and alert.risk_band is None
    assert tx.alert is alert

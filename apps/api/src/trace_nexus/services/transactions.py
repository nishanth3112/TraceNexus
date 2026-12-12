from datetime import UTC
from uuid import UUID

from sqlalchemy import Select, or_, select, tuple_
from sqlalchemy.orm import Session

from trace_nexus.api.errors import NotFoundError
from trace_nexus.db.models import Alert, Transaction
from trace_nexus.schemas import shared
from trace_nexus.schemas.api import Page, TransactionQuery
from trace_nexus.services.pagination import decode_cursor, encode_cursor


def to_schema(tx: Transaction, alert_id: UUID | None) -> shared.Transaction:
    return shared.Transaction(
        id=tx.id,
        tx_hash=tx.tx_hash,
        log_index=tx.log_index,
        block_number=tx.block_number,
        block_time=tx.block_time.astimezone(UTC),
        from_address=tx.from_address,
        to_address=tx.to_address,
        token=tx.token,
        value=str(int(tx.value)),
        decimals=tx.decimals,
        value_usd=tx.value_usd,
        alert_id=alert_id,
    )


def _with_alert_id() -> Select:
    return select(Transaction, Alert.id).outerjoin(Alert, Alert.transaction_id == Transaction.id)


def _filtered(stmt: Select, q: TransactionQuery) -> Select:
    if q.token is not None:
        stmt = stmt.where(Transaction.token == q.token.value)
    if q.address is not None:
        stmt = stmt.where(or_(Transaction.from_address == q.address,
                              Transaction.to_address == q.address))  # fmt: skip
    if q.flagged is not None:
        stmt = stmt.where(Alert.id.is_not(None) if q.flagged else Alert.id.is_(None))
    if q.min_usd is not None:
        stmt = stmt.where(Transaction.value_usd >= q.min_usd)
    if q.cursor is not None:
        stmt = stmt.where(tuple_(Transaction.block_time, Transaction.id) < decode_cursor(q.cursor))
    return stmt


def list_transactions(db: Session, q: TransactionQuery) -> Page[shared.Transaction]:
    """Newest first; filters are optional and combine with AND."""
    stmt = _filtered(_with_alert_id(), q)
    stmt = stmt.order_by(Transaction.block_time.desc(), Transaction.id.desc()).limit(q.limit + 1)
    rows = db.execute(stmt).all()
    page = rows[: q.limit]
    next_cursor = None
    if len(rows) > q.limit:
        last = page[-1][0]
        next_cursor = encode_cursor(last.block_time, last.id)
    return Page(items=[to_schema(tx, alert_id) for tx, alert_id in page], next_cursor=next_cursor)


def get_transaction(db: Session, transaction_id: UUID) -> shared.Transaction:
    row = db.execute(_with_alert_id().where(Transaction.id == transaction_id)).first()
    if row is None:
        raise NotFoundError("Transaction not found")
    return to_schema(*row)

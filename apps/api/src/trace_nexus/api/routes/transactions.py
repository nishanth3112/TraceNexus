from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from trace_nexus.db.session import get_db
from trace_nexus.schemas.api import Page, TransactionQuery
from trace_nexus.schemas.shared import Transaction
from trace_nexus.services import transactions

router = APIRouter(prefix="/api/transactions", tags=["transactions"])
Db = Annotated[Session, Depends(get_db)]


@router.get("")
def list_transactions(q: Annotated[TransactionQuery, Query()], db: Db) -> Page[Transaction]:
    return transactions.list_transactions(db, q)


@router.get("/{transaction_id}")
def get_transaction(transaction_id: UUID, db: Db) -> Transaction:
    return transactions.get_transaction(db, transaction_id)

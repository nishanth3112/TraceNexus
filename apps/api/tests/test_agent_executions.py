import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trace_nexus.db.models import AgentExecution


def make_execution(**overrides: object) -> AgentExecution:
    fields: dict[str, object] = {
        "investigation_id": uuid.uuid4(),
        "task": "decision",
        "model": "gemini-3.5-flash-lite",
        "provider": "google",
        "reason": "task=decision: strongest reasoning",
        "fallback": False,
        "input_tokens": 1200,
        "output_tokens": 300,
        "latency_ms": 4100,
        "cost_usd": Decimal("0.00111"),
        "success": True,
        "error_code": None,
    }
    return AgentExecution(**(fields | overrides))


def test_execution_round_trips_with_created_at(db: Session) -> None:
    db.add(make_execution())
    db.flush()
    row = db.scalars(select(AgentExecution)).one()
    assert row.created_at is not None
    assert row.cost_usd == Decimal("0.00111000")


def test_chat_calls_have_no_investigation(db: Session) -> None:
    db.add(make_execution(investigation_id=None, task="chat"))
    db.flush()
    assert db.scalars(select(AgentExecution)).one().investigation_id is None


@pytest.mark.parametrize(
    "overrides",
    [{"task": "summarize"}, {"provider": "openai"}],
)
def test_unknown_values_are_rejected(db: Session, overrides: dict[str, object]) -> None:
    db.add(make_execution(**overrides))
    with pytest.raises(IntegrityError):
        db.flush()

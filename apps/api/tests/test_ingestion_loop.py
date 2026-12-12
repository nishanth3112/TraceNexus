import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trace_nexus.db.session import SessionLocal, engine
from trace_nexus.main import app
from trace_nexus.services import ingestion


@pytest.fixture
def ticks(monkeypatch: pytest.MonkeyPatch) -> list[Session]:
    seen: list[Session] = []

    def fake_run_tick(db: Session, rng: Any = None) -> ingestion.TickResult:
        seen.append(db)
        return ingestion.TickResult()

    monkeypatch.setattr(ingestion, "run_tick", fake_run_tick)
    return seen


def test_locked_tick_runs_when_no_one_else_holds_the_lock(ticks: list[Session]) -> None:
    assert ingestion.run_locked_tick(SessionLocal) is not None
    assert len(ticks) == 1


def test_locked_tick_is_skipped_while_another_process_runs(ticks: list[Session]) -> None:
    with engine.connect() as other:
        assert other.scalar(select(func.pg_try_advisory_lock(ingestion.LOCK_ID)))
        try:
            assert ingestion.run_locked_tick(SessionLocal) is None
        finally:
            other.scalar(select(func.pg_advisory_unlock(ingestion.LOCK_ID)))
    assert ticks == []


def test_loop_keeps_going_after_a_failed_tick(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def flaky(_: Any) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database down")
        raise asyncio.CancelledError  # stop the test loop on the second tick

    monkeypatch.setattr(ingestion, "run_locked_tick", flaky)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(ingestion.run_forever(interval=0))
    assert len(calls) == 2


@pytest.mark.parametrize("enabled", [True, False])
def test_app_starts_the_loop_only_when_enabled(
    monkeypatch: pytest.MonkeyPatch, enabled: bool
) -> None:
    started = []

    async def fake_run_forever(interval: float = 60.0) -> None:
        started.append(interval)
        await asyncio.Event().wait()  # runs until the app cancels it on shutdown

    monkeypatch.setattr(ingestion.settings, "ingestion_enabled", enabled)
    monkeypatch.setattr(ingestion, "run_forever", fake_run_forever)
    with TestClient(app):
        pass
    assert bool(started) is enabled

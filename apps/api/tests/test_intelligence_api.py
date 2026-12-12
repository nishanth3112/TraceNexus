import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from trace_nexus.db.models import AgentExecution
from trace_nexus.services import intelligence

GEMINI, QWEN = "gemini-3.5-flash-lite", "qwen/qwen3-32b"
EVAL = {
    "run_at": "2026-12-12T11:30:00Z", "scenario_count": 20, "llm_mode": "live",
    "setups": [{"setup": "rules_ml", "accuracy": 0.6, "citation_rate": None, "avg_cost_usd": 0.0,
                "avg_latency_ms": 40}],
    "results": [],
}  # fmt: skip


def call(model: str, reason: str, **overrides: Any) -> AgentExecution:
    fields: dict[str, Any] = {
        "task": "decision", "model": model,
        "provider": "google" if model == GEMINI else "openrouter", "reason": reason,
        "fallback": False, "input_tokens": 1000, "output_tokens": 100, "latency_ms": 2000,
        "cost_usd": Decimal("0.001"), "success": True,
    }  # fmt: skip
    return AgentExecution(**(fields | overrides))


@pytest.fixture
def no_eval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "latest.json"
    monkeypatch.setattr(intelligence, "LATEST_EVAL", path)
    return path


def test_summary_aggregates_every_model_call(
    client: TestClient, db: Session, no_eval: Path
) -> None:
    db.add_all(
        [
            call(GEMINI, "task=decision: strongest reasoning", latency_ms=4000),
            call(GEMINI, "task=decision: strongest reasoning", success=False),
            call(QWEN, "fallback: primary rate-limited", fallback=True, cost_usd=Decimal("0.0005")),
        ]
    )
    db.flush()
    body = client.get("/api/intelligence/summary").json()
    assert body["total_calls"] == 3
    assert body["total_cost_usd"] == pytest.approx(0.0025)
    assert body["fallback_rate"] == pytest.approx(1 / 3)
    gemini, qwen = body["models"]  # busiest first
    assert gemini == {
        "model": GEMINI, "provider": "google", "calls": 2, "input_tokens": 2000,
        "output_tokens": 200, "cost_usd": 0.002, "avg_latency_ms": 3000, "errors": 1,
    }  # fmt: skip
    assert qwen["model"] == QWEN and qwen["calls"] == 1
    assert body["routing_reasons"] == [
        {"reason": "task=decision: strongest reasoning", "calls": 2},
        {"reason": "fallback: primary rate-limited", "calls": 1},
    ]
    assert body["latest_eval"] is None


def test_no_calls_yet(client: TestClient, no_eval: Path) -> None:
    body = client.get("/api/intelligence/summary").json()
    assert (body["total_calls"], body["total_cost_usd"], body["fallback_rate"]) == (0, 0.0, 0.0)
    assert (body["models"], body["routing_reasons"]) == ([], [])


def test_latest_eval_comes_from_the_saved_run(client: TestClient, no_eval: Path) -> None:
    no_eval.write_text(json.dumps(EVAL))
    latest = client.get("/api/intelligence/summary").json()["latest_eval"]
    assert latest == {k: EVAL[k] for k in ("run_at", "scenario_count", "setups")}

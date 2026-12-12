import contextlib
import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from trace_nexus.db.models import AgentExecution
from trace_nexus.llm import gateway
from trace_nexus.llm.catalog import GEMINI, LLAMA, Model
from trace_nexus.llm.gateway import GatewayError, complete
from trace_nexus.llm.providers import ProviderError, ProviderResult
from trace_nexus.schemas.enums import RiskBand, Task
from trace_nexus.schemas.shared import CallContext

MESSAGES = [{"role": "system", "content": "Decide."}, {"role": "user", "content": "Alert X."}]
GOOD = '{"verdict": "escalate", "confidence": 0.9}'
OK = ProviderResult(GOOD, 1000, 200)


class Verdict(BaseModel):
    verdict: str
    confidence: float


Reply = ProviderResult | ProviderError


@pytest.fixture(autouse=True)
def gateway_env(db: Session, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Rows go to the test's rolled-back session; health starts clean; sleeps are recorded."""
    sleeps: list[float] = []
    monkeypatch.setattr(gateway, "_session", lambda: contextlib.nullcontext(db))
    monkeypatch.setattr(gateway, "_failures", {})
    monkeypatch.setattr(gateway, "_sleep", sleeps.append)
    return sleeps


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[tuple[str, list[dict]]]]:
    """fake(model_id=[replies...]) serves replies in order per model, in live mode."""

    def install(**replies: list[Reply]) -> list[tuple[str, list[dict]]]:
        queues = {k.replace("_", "-"): list(v) for k, v in replies.items()}
        calls: list[tuple[str, list[dict]]] = []

        def call_model(model: Model, messages: list[dict], schema: dict) -> ProviderResult:
            calls.append((model.id, messages))
            key = model.id.split("/")[-1].replace(".", "-")
            reply = queues[key].pop(0)
            if isinstance(reply, ProviderError):
                raise reply
            return reply

        monkeypatch.setattr(gateway, "call_model", call_model)
        monkeypatch.setattr(gateway.settings, "llm_mode", "live")
        return calls

    return install


def rows(db: Session) -> list[AgentExecution]:
    return list(db.scalars(select(AgentExecution).order_by(AgentExecution.created_at)))


def ctx(investigation_id: uuid.UUID | None = None, band: RiskBand | None = None) -> CallContext:
    return CallContext(investigation_id=investigation_id, risk_band=band)


def err(code: str, input_tokens: int = 0, output_tokens: int = 0) -> ProviderError:
    return ProviderError(code, f"fake {code}", input_tokens, output_tokens)


@pytest.fixture
def case_id() -> uuid.UUID:
    return uuid.uuid4()


def test_mock_mode_returns_an_instance_and_logs_a_free_row(db: Session, case_id: uuid.UUID) -> None:
    result = complete(Task.DECISION, MESSAGES, Verdict, ctx(case_id))
    assert isinstance(result, Verdict)
    [row] = rows(db)
    assert (row.investigation_id, row.task, row.model, row.provider) == (
        case_id,
        "decision",
        "gemini-3.5-flash-lite",
        "google",
    )
    assert row.reason == "task=decision: strongest reasoning"
    assert (row.fallback, row.success, row.error_code, row.cost_usd) == (False, True, None, 0)
    assert row.input_tokens > 0


def test_live_call_is_priced_from_the_catalog(db: Session, fake: Callable) -> None:
    fake(gemini_3_5_flash_lite=[OK])
    assert complete(Task.DECISION, MESSAGES, Verdict, ctx()) == Verdict(
        verdict="escalate", confidence=0.9
    )
    [row] = rows(db)
    assert (row.input_tokens, row.output_tokens) == (1000, 200)
    assert row.cost_usd == Decimal("0.00080000")  # 1000 * 0.30/1M + 200 * 2.50/1M


def test_a_reported_cost_beats_the_list_price(db: Session, fake: Callable) -> None:
    fake(llama_3_3_70b_instruct=[ProviderResult(GOOD, 182, 40, Decimal("0.00013898"))])
    complete(Task.TRIAGE, MESSAGES, Verdict, ctx())
    assert rows(db)[0].cost_usd == Decimal("0.00013898")


def test_rate_limits_and_server_errors_retry_with_backoff(
    db: Session, fake: Callable, gateway_env: list[float]
) -> None:
    calls = fake(gemini_3_5_flash_lite=[err("rate_limited"), err("server_error"), OK])
    complete(Task.DECISION, MESSAGES, Verdict, ctx())
    assert len(calls) == 3
    assert gateway_env == [1.0, 2.0]
    [row] = rows(db)  # retries fold into one row
    assert row.success


def test_exhausted_retries_fall_back(db: Session, fake: Callable) -> None:
    fake(gemini_3_5_flash_lite=[err("rate_limited")] * 3, llama_3_3_70b_instruct=[OK])
    complete(Task.DECISION, MESSAGES, Verdict, ctx())
    first, second = rows(db)
    assert (first.model, first.success, first.error_code, first.fallback) == (
        GEMINI.id,
        False,
        "rate_limited",
        False,
    )
    assert (second.model, second.success, second.fallback) == (LLAMA.id, True, True)
    assert second.reason == "fallback: primary rate-limited"


@pytest.mark.parametrize("code", ["timeout", "auth_error", "request_error"])
def test_timeouts_auth_and_request_errors_fall_back_without_retry(
    db: Session, fake: Callable, gateway_env: list[float], code: str
) -> None:
    calls = fake(gemini_3_5_flash_lite=[err(code)], llama_3_3_70b_instruct=[OK])
    complete(Task.DECISION, MESSAGES, Verdict, ctx())
    assert [model for model, _ in calls] == [GEMINI.id, LLAMA.id]
    assert gateway_env == []
    assert rows(db)[1].reason == "fallback: primary " + code.replace("_error", " error")


def test_invalid_output_gets_one_repair_on_the_same_model(db: Session, fake: Callable) -> None:
    calls = fake(gemini_3_5_flash_lite=[ProviderResult('{"verdict": 1}', 900, 50), OK])
    complete(Task.DECISION, MESSAGES, Verdict, ctx())

    repair_messages = calls[1][1]
    assert repair_messages[: len(MESSAGES)] == MESSAGES
    assert repair_messages[-2] == {"role": "assistant", "content": '{"verdict": 1}'}
    assert "confidence" in repair_messages[-1]["content"]  # the validation error is quoted

    first, second = rows(db)
    assert (first.success, first.error_code, first.input_tokens, first.output_tokens) == (
        False,
        "invalid_output",
        900,
        50,
    )
    assert first.cost_usd > 0  # tokens of a bad reply are still billed
    assert (second.model, second.success) == (GEMINI.id, True)
    assert second.reason == "repair: task=decision: strongest reasoning"


def test_failed_repair_moves_to_the_fallback(db: Session, fake: Callable) -> None:
    bad = ProviderResult("not json", 10, 5)
    fake(gemini_3_5_flash_lite=[bad, bad], llama_3_3_70b_instruct=[OK])
    complete(Task.DECISION, MESSAGES, Verdict, ctx())
    assert [(r.model, r.success) for r in rows(db)] == [
        (GEMINI.id, False),
        (GEMINI.id, False),
        (LLAMA.id, True),
    ]
    assert rows(db)[2].reason == "fallback: primary invalid output"


def test_every_model_failing_raises_with_the_last_code(db: Session, fake: Callable) -> None:
    fake(gemini_3_5_flash_lite=[err("auth_error")], llama_3_3_70b_instruct=[err("timeout")])
    with pytest.raises(GatewayError) as raised:
        complete(Task.DECISION, MESSAGES, Verdict, ctx())
    assert raised.value.code == "timeout"
    assert len(rows(db)) == 2


def add_rows(db: Session, investigation_id: uuid.UUID | None, count: int) -> None:
    for _ in range(count):
        db.add(
            AgentExecution(
                investigation_id=investigation_id,
                task="triage",
                model=LLAMA.id,
                provider="openrouter",
                reason="task=triage: fast summary",
                fallback=False,
                input_tokens=0,
                output_tokens=0,
                latency_ms=0,
                cost_usd=0,
                success=True,
            )
        )
    db.flush()


def test_spent_budget_raises_without_calling(
    db: Session, fake: Callable, case_id: uuid.UUID
) -> None:
    calls = fake()
    add_rows(db, case_id, 12)
    with pytest.raises(GatewayError) as raised:
        complete(Task.DECISION, MESSAGES, Verdict, ctx(case_id))
    assert raised.value.code == "budget_exceeded"
    assert calls == []
    assert len(rows(db)) == 12


def test_last_two_calls_are_kept_for_the_decision(db: Session, case_id: uuid.UUID) -> None:
    add_rows(db, case_id, 10)
    with pytest.raises(GatewayError, match="budget"):
        complete(Task.TRIAGE, MESSAGES, Verdict, ctx(case_id))
    complete(Task.DECISION, MESSAGES, Verdict, ctx(case_id))


def test_budget_runs_out_between_attempts(db: Session, fake: Callable, case_id: uuid.UUID) -> None:
    add_rows(db, case_id, 11)
    fake(gemini_3_5_flash_lite=[err("timeout")])
    with pytest.raises(GatewayError) as raised:
        complete(Task.DECISION, MESSAGES, Verdict, ctx(case_id))
    assert raised.value.code == "budget_exceeded"
    assert len(rows(db)) == 12


def test_chat_without_an_investigation_is_not_capped(db: Session) -> None:
    add_rows(db, None, 20)
    complete(Task.CHAT, MESSAGES, Verdict, ctx())


def test_medium_risk_routes_to_gemini(db: Session) -> None:
    complete(Task.TRIAGE, MESSAGES, Verdict, ctx(band=RiskBand.MEDIUM))
    assert rows(db)[0].reason == "risk_band=medium: near threshold"


def test_a_repeatedly_failing_model_is_skipped_for_a_while(db: Session, fake: Callable) -> None:
    fake(
        gemini_3_5_flash_lite=[err("server_error")] * 9,
        llama_3_3_70b_instruct=[OK] * 4,
    )
    for _ in range(3):
        complete(Task.DECISION, MESSAGES, Verdict, ctx())
    complete(Task.DECISION, MESSAGES, Verdict, ctx())
    last = rows(db)[-1]
    assert (last.model, last.reason, last.fallback) == (
        LLAMA.id,
        "fallback: primary unhealthy",
        True,
    )


def test_unhealthy_marks_expire(monkeypatch: pytest.MonkeyPatch, fake: Callable) -> None:
    now = [1000.0]
    monkeypatch.setattr(gateway, "_clock", lambda: now[0])
    fake(gemini_3_5_flash_lite=[err("timeout")] * 3 + [OK], llama_3_3_70b_instruct=[OK] * 3)
    for _ in range(3):
        complete(Task.DECISION, MESSAGES, Verdict, ctx())
    now[0] += 301
    assert gateway._unhealthy() == set()


def test_a_forced_model_serves_every_task_without_routing_or_fallback(
    db: Session, fake: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake(qwen3_32b=[OK, err("timeout")])
    monkeypatch.setenv("LLM_FORCE_MODEL", "qwen/qwen3-32b")  # read at call time
    complete(Task.DECISION, MESSAGES, Verdict, ctx(band=RiskBand.HIGH))
    with pytest.raises(GatewayError) as caught:
        complete(Task.TRIAGE, MESSAGES, Verdict, ctx())
    assert caught.value.code == "timeout"
    assert [model for model, _ in calls] == ["qwen/qwen3-32b"] * 2  # no fallback attempted
    assert [(r.model, r.reason, r.fallback) for r in rows(db)] == [
        ("qwen/qwen3-32b", "forced: qwen/qwen3-32b", False)
    ] * 2


def test_an_unknown_forced_model_is_a_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_FORCE_MODEL", "gpt-x")
    with pytest.raises(ValueError, match="LLM_FORCE_MODEL"):
        complete(Task.CHAT, MESSAGES, Verdict, ctx())

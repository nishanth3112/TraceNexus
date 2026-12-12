"""The one way to call a model (docs/api_contracts.md section 5).

complete() routes the call, retries rate limits and server errors, gives an invalid reply one
repair on the same model, falls back to a second model, and writes one agent_executions row per
model attempt in its own committed session. An investigation gets 12 attempts; the last 2 are
kept for the decision. Chat (no investigation) is not capped.
LLM_FORCE_MODEL, if set, pins every call to one model (no routing, no fallback), for evals.
"""

import os
import threading
import time
from collections import deque
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trace_nexus.config import settings
from trace_nexus.db.models import AgentExecution
from trace_nexus.db.session import SessionLocal
from trace_nexus.llm.catalog import MODELS, Model, cost_usd
from trace_nexus.llm.mock import mock_call
from trace_nexus.llm.providers import ProviderError, ProviderResult, call_model
from trace_nexus.llm.router import route, within_budget
from trace_nexus.schemas.enums import Task
from trace_nexus.schemas.shared import CallContext

RETRY_DELAYS = (1.0, 2.0)  # seconds before the 2nd and 3rd try
RETRYABLE = {"rate_limited", "server_error"}  # anything else falls back at once
HEALTH_WINDOW_SECONDS = 300.0
UNHEALTHY_AFTER = 3  # failed attempts within the window
FAILURE_LABELS = {
    "rate_limited": "rate-limited",
    "server_error": "server error",
    "timeout": "timeout",
    "auth_error": "auth error",
    "request_error": "request error",
    "invalid_output": "invalid output",
}
REPAIR_PROMPT = (
    "Your last reply did not match the required JSON schema. Validation errors:\n{errors}\n"
    "Reply again with only the corrected JSON object."
)

_session: Callable[[], AbstractContextManager[Session]] = SessionLocal
_sleep: Callable[[float], None] = time.sleep
_clock: Callable[[], float] = time.monotonic
_failures: dict[str, deque[float]] = {}  # model id -> times of failed attempts, this process
_lock = threading.Lock()


class GatewayError(Exception):
    """`code`: an agent_executions error_code, or budget_exceeded (docs/api_contracts.md Ã‚Â§5)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class _InvalidOutput(Exception):
    def __init__(self, text: str, errors: str) -> None:
        super().__init__(errors)
        self.text, self.errors = text, errors


@dataclass(frozen=True)
class _Call:
    task: Task
    messages: list[dict[str, str]]
    schema: type[BaseModel]
    json_schema: dict[str, Any]
    ctx: CallContext


def complete[T: BaseModel](
    task: Task, messages: list[dict[str, str]], schema: type[T], ctx: CallContext
) -> T:
    """A validated `schema` instance from the routed model, or GatewayError."""
    call = _Call(task, messages, schema, schema.model_json_schema(), ctx)
    forced = os.environ.get("LLM_FORCE_MODEL")  # read per call, so evals can switch models
    if forced:
        if forced not in MODELS:
            raise ValueError(f"LLM_FORCE_MODEL={forced!r} is not one of {sorted(MODELS)}")
        return cast(T, _with_repair(call, MODELS[forced], f"forced: {forced}", False))
    est_tokens = sum(len(m["content"]) for m in messages) // 4
    picked = route(task, ctx.risk_band, est_tokens, _unhealthy())
    try:
        result = _with_repair(
            call, picked.primary, picked.reason, picked.reason.startswith("fallback:")
        )
    except GatewayError as exc:
        if exc.code == "budget_exceeded" or picked.fallback is None:
            raise
        reason = f"fallback: primary {FAILURE_LABELS[exc.code]}"
        result = _with_repair(call, picked.fallback, reason, True)
    return cast(T, result)


def _with_repair(call: _Call, model: Model, reason: str, fallback: bool) -> BaseModel:
    try:
        return _attempt(call, model, call.messages, reason, fallback)
    except _InvalidOutput as bad:
        repair = [
            *call.messages,
            {"role": "assistant", "content": bad.text},
            {"role": "user", "content": REPAIR_PROMPT.format(errors=bad.errors)},
        ]
        try:
            return _attempt(call, model, repair, f"repair: {reason}", fallback)
        except _InvalidOutput as exc:
            raise GatewayError("invalid_output", f"{model.id}: invalid after repair") from exc


def _attempt(
    call: _Call, model: Model, messages: list[dict[str, str]], reason: str, fallback: bool
) -> BaseModel:
    """One model attempt (one row): the call with its retries, then validation."""
    investigation_id = call.ctx.investigation_id
    if investigation_id and not within_budget(call.task, _calls_used(investigation_id)):
        raise GatewayError("budget_exceeded", f"investigation {investigation_id}: budget spent")
    row = AgentExecution(
        investigation_id=investigation_id,
        task=call.task.value,
        model=model.id,
        provider=model.provider,
        reason=reason,
        fallback=fallback,
    )
    start = _clock()
    try:
        result = _call_with_retries(call, model, messages)
    except ProviderError as exc:
        if exc.code != "invalid_output":
            _record_failure(model)
        _save(row, start, exc.input_tokens, exc.output_tokens, exc.code)
        raise GatewayError(exc.code, str(exc)) from exc
    try:
        instance = call.schema.model_validate_json(result.text)
    except ValidationError as exc:
        _save(row, start, result.input_tokens, result.output_tokens, "invalid_output")
        raise _InvalidOutput(result.text, str(exc)) from exc
    _save(row, start, result.input_tokens, result.output_tokens, None, result.cost_usd)
    return instance


def _call_with_retries(call: _Call, model: Model, messages: list[dict[str, str]]) -> ProviderResult:
    if settings.llm_mode == "mock":
        return mock_call(call.task, call.schema, messages)
    for delay in (*RETRY_DELAYS, None):
        try:
            return call_model(model, messages, call.json_schema)
        except ProviderError as exc:
            if exc.code not in RETRYABLE or delay is None:
                raise
            _sleep(delay)
    raise AssertionError("unreachable")


def _save(
    row: AgentExecution,
    start: float,
    input_tokens: int,
    output_tokens: int,
    error: str | None,
    reported_cost: Decimal | None = None,
) -> None:
    model_cost = cost_usd(MODELS[row.model], input_tokens, output_tokens)
    row.input_tokens, row.output_tokens = input_tokens, output_tokens
    row.latency_ms = int((_clock() - start) * 1000)
    if settings.llm_mode == "mock":
        row.cost_usd = Decimal(0)
    else:  # what the provider reported it charged, else the catalog's list price
        row.cost_usd = reported_cost if reported_cost is not None else model_cost
    row.success, row.error_code = error is None, error
    with _session() as session:
        session.add(row)
        session.commit()


def _calls_used(investigation_id: UUID) -> int:
    with _session() as session:
        query = select(func.count()).where(AgentExecution.investigation_id == investigation_id)
        return session.scalar(query) or 0


def _record_failure(model: Model) -> None:
    with _lock:
        _failures.setdefault(model.id, deque()).append(_clock())


def _unhealthy() -> set[str]:
    """Models with UNHEALTHY_AFTER or more failed attempts in the last HEALTH_WINDOW_SECONDS."""
    cutoff = _clock() - HEALTH_WINDOW_SECONDS
    with _lock:
        for times in _failures.values():
            while times and times[0] < cutoff:
                times.popleft()
        return {model_id for model_id, times in _failures.items() if len(times) >= UNHEALTHY_AFTER}

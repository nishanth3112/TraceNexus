import pytest

from trace_nexus.llm.catalog import GEMINI, LLAMA, QWEN
from trace_nexus.llm.router import Route, route, within_budget
from trace_nexus.schemas.enums import RiskBand, Task


@pytest.mark.parametrize(
    ("task", "expected"),
    [
        (Task.CHAT, Route(LLAMA, QWEN, "task=chat: fast summary")),
        (Task.TRIAGE, Route(LLAMA, QWEN, "task=triage: fast summary")),
        (Task.BEHAVIORAL, Route(QWEN, GEMINI, "task=behavioral: tool use")),
        (Task.POLICY, Route(QWEN, LLAMA, "task=policy: retrieval summary")),
        (Task.DECISION, Route(GEMINI, LLAMA, "task=decision: strongest reasoning")),
    ],
)
def test_each_task_has_a_primary_and_fallback(task: Task, expected: Route) -> None:
    assert route(task, None, 1000, set()) == expected


@pytest.mark.parametrize("task", [Task.TRIAGE, Task.BEHAVIORAL, Task.POLICY])
def test_medium_risk_goes_to_gemini_first(task: Task) -> None:
    usual = route(task, None, 1000, set())
    assert route(task, RiskBand.MEDIUM, 1000, set()) == Route(
        GEMINI, usual.primary, "risk_band=medium: near threshold"
    )


@pytest.mark.parametrize("band", [RiskBand.LOW, RiskBand.HIGH])
def test_clear_risk_bands_keep_the_task_route(band: RiskBand) -> None:
    assert route(Task.TRIAGE, band, 1000, set()).primary == LLAMA


def test_medium_risk_chat_keeps_the_task_route() -> None:
    assert route(Task.CHAT, RiskBand.MEDIUM, 1000, set()).primary == LLAMA


def test_large_input_goes_to_gemini_with_llama_fallback() -> None:
    assert route(Task.POLICY, None, 30_000, set()) == Route(GEMINI, LLAMA, "context: large input")


def test_input_too_large_for_llama_has_no_fallback() -> None:
    assert route(Task.TRIAGE, None, 200_000, set()) == Route(GEMINI, None, "context: large input")


def test_unhealthy_primary_swaps_with_its_fallback() -> None:
    assert route(Task.DECISION, None, 1000, {GEMINI.id}) == Route(
        LLAMA, GEMINI, "fallback: primary unhealthy"
    )


def test_no_swap_when_the_fallback_is_unhealthy_too() -> None:
    assert route(Task.DECISION, None, 1000, {GEMINI.id, LLAMA.id}).primary == GEMINI


def test_no_swap_without_a_fallback() -> None:
    assert route(Task.TRIAGE, None, 200_000, {GEMINI.id}).primary == GEMINI


@pytest.mark.parametrize(
    ("task", "calls_used", "allowed"),
    [
        (Task.TRIAGE, 0, True),
        (Task.TRIAGE, 9, True),  # 3 left: this call still leaves 2 for the decision
        (Task.TRIAGE, 10, False),  # only the decision's 2 left
        (Task.DECISION, 10, True),
        (Task.DECISION, 11, True),
        (Task.DECISION, 12, False),
    ],
)
def test_budget_keeps_the_last_two_calls_for_the_decision(
    task: Task, calls_used: int, allowed: bool
) -> None:
    assert within_budget(task, calls_used) is allowed

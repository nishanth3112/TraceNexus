"""Pure routing rules: which model serves a call, which backs it up, and why. No I/O."""

from dataclasses import dataclass

from trace_nexus.llm.catalog import GEMINI, LLAMA, QWEN, Model
from trace_nexus.schemas.enums import RiskBand, Task

MAX_CALLS = 12  # model attempts per investigation
DECISION_RESERVE = 2  # the last calls, kept for the decision task
LARGE_INPUT_TOKENS = 24_000

# task -> (primary, fallback, reason)
TASK_ROUTES: dict[Task, tuple[Model, Model, str]] = {
    Task.CHAT: (LLAMA, QWEN, "fast summary"),
    Task.TRIAGE: (LLAMA, QWEN, "fast summary"),
    Task.BEHAVIORAL: (QWEN, GEMINI, "tool use"),
    Task.POLICY: (QWEN, LLAMA, "retrieval summary"),
    Task.DECISION: (GEMINI, LLAMA, "strongest reasoning"),
}
NEAR_THRESHOLD_TASKS = {Task.TRIAGE, Task.BEHAVIORAL, Task.POLICY}


@dataclass(frozen=True)
class Route:
    primary: Model
    fallback: Model | None
    reason: str


def within_budget(task: Task, calls_used: int) -> bool:
    """Whether an investigation that has made `calls_used` attempts may make one more."""
    remaining = MAX_CALLS - calls_used
    return remaining > (0 if task == Task.DECISION else DECISION_RESERVE)


def _fits(model: Model, est_tokens: int) -> bool:
    return est_tokens + model.max_output_tokens <= model.context_tokens


def _pick(task: Task, risk_band: RiskBand | None, est_tokens: int) -> Route:
    primary, fallback, why = TASK_ROUTES[task]
    if est_tokens > LARGE_INPUT_TOKENS:
        return Route(GEMINI, LLAMA if _fits(LLAMA, est_tokens) else None, "context: large input")
    if risk_band == RiskBand.MEDIUM and task in NEAR_THRESHOLD_TASKS:
        return Route(GEMINI, primary, "risk_band=medium: near threshold")
    return Route(primary, fallback, f"task={task}: {why}")


def route(task: Task, risk_band: RiskBand | None, est_tokens: int, unhealthy: set[str]) -> Route:
    """`unhealthy` holds the ids of models that failed repeatedly in the last few minutes."""
    picked = _pick(task, risk_band, est_tokens)
    if picked.fallback and picked.primary.id in unhealthy and picked.fallback.id not in unhealthy:
        return Route(picked.fallback, picked.primary, "fallback: primary unhealthy")
    return picked

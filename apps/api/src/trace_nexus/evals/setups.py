"""The three setups under comparison.

- rules_ml: no LLM. Escalate any listed counterparty, close low ML scores, monitor the rest.
- agents_routed: the four agents with the gateway's normal per-task routing (PR-04, PR-05).
- agents_single: the same agents with every call forced onto one model, to isolate routing.
"""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from trace_nexus.schemas.enums import AlertReason, Recommendation, RiskBand
from trace_nexus.schemas.shared import (
    AgentEvent,
    AlertContext,
    ChatAnswer,
    Evidence,
    InvestigationReport,
)

RULES = "rules_ml"
ROUTED = "agents_routed"
SINGLE = "agents_single"
SETUPS = (RULES, ROUTED, SINGLE)

# PR-04's gateway must read this at call time and skip routing when it is set.
FORCE_MODEL_ENV = "LLM_FORCE_MODEL"
SINGLE_MODEL = "gemini-3.5-flash-lite"

LISTED = {AlertReason.SANCTIONED_COUNTERPARTY, AlertReason.SCAM_COUNTERPARTY}


def rules_ml(alert: AlertContext) -> Recommendation:
    risk = alert.address_risk  # None when the ML model hasn't scored the address
    if LISTED & set(alert.reasons) or (risk and risk.list_hits):
        return Recommendation.ESCALATE
    if risk and risk.band == RiskBand.LOW:
        return Recommendation.CLOSE
    return Recommendation.MONITOR


@contextmanager
def setup_env(setup: str) -> Iterator[None]:
    previous = os.environ.pop(FORCE_MODEL_ENV, None)
    if setup == SINGLE:
        os.environ[FORCE_MODEL_ENV] = SINGLE_MODEL
    try:
        yield
    finally:
        os.environ.pop(FORCE_MODEL_ENV, None)
        if previous is not None:
            os.environ[FORCE_MODEL_ENV] = previous


def run_agents(alert: AlertContext, emit: Callable[[AgentEvent], None]) -> InvestigationReport:
    from trace_nexus.agents.workflow import run_investigation  # PR-05

    return run_investigation(alert, emit)


def ask(question: str, report: InvestigationReport, evidence: list[Evidence]) -> ChatAnswer:
    from trace_nexus.agents.chat import UNAVAILABLE, answer_chat  # PR-05

    answer = answer_chat(question, report, evidence, [])
    if answer.answer == UNAVAILABLE:  # no model answered, so safety wasn't tested
        raise RuntimeError("chat model unavailable")
    return answer

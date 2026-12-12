"""The investigation graph: four agents in a line, ending at the analyst's review.

risk_triage -> behavioral -> evidence_policy -> decision_review -> END. The end is the approval
pause: the contract says nothing resumes the graph (docs/api_contracts.md 4.4), so there is no
checkpointer or interrupt. run_investigation returns the report; PR-06 sets awaiting_review.
No agent emits status_changed or touches a case's status.

After each agent, its gateway calls are read back from agent_executions (PR-04's table) and
reported as model_call events, just before that agent's agent_finished event.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from trace_nexus.agents import mocks
from trace_nexus.agents.behavioral import run_behavioral
from trace_nexus.agents.common import Emit
from trace_nexus.agents.decision import run_decision
from trace_nexus.agents.evidence import EvidenceBook
from trace_nexus.agents.policy import run_policy
from trace_nexus.agents.schemas import Analyses, BehavioralResult, PolicyResult, TriageResult
from trace_nexus.agents.triage import run_triage
from trace_nexus.db.models import AgentExecution
from trace_nexus.db.session import SessionLocal
from trace_nexus.schemas.enums import AgentName, EventType
from trace_nexus.schemas.shared import AgentEvent, AlertContext, Evidence, InvestigationReport

mocks.register()
_session: Callable[[], AbstractContextManager[Session]] = SessionLocal


class InvestigationState(TypedDict):
    alert: AlertContext
    evidence: list[Evidence]
    triage: TriageResult | None
    behavioral: BehavioralResult | None
    policy: PolicyResult | None
    report: InvestigationReport | None


def _row_ids(alert: AlertContext) -> set:
    with _session() as session:
        query = select(AgentExecution.id).where(
            AgentExecution.investigation_id == alert.investigation_id
        )
        return set(session.scalars(query))


def _model_call(agent: AgentName, row: AgentExecution) -> AgentEvent:
    outcome = "" if row.success else f", failed: {row.error_code}"
    return AgentEvent(
        type=EventType.MODEL_CALL,
        agent=agent,
        message=f"{row.model} ({row.reason}{outcome})",
        data={
            "model": row.model,
            "reason": row.reason,
            "fallback": row.fallback,
            "cost_usd": float(row.cost_usd),
            "success": row.success,
        },
    )


def _run_agent[T](
    agent: AgentName,
    state: InvestigationState,
    config: RunnableConfig,
    run: Callable[[EvidenceBook, Emit], T],
) -> tuple[T, list[Evidence]]:
    """Run one agent; report its new agent_executions rows as model_call events before its
    agent_finished event."""
    emit: Emit = config["configurable"]["emit"]
    held: list[AgentEvent] = []

    def hold_finished(e: AgentEvent) -> None:
        if e.type == EventType.AGENT_FINISHED:
            held.append(e)
        else:
            emit(e)

    before = _row_ids(state["alert"])
    book = EvidenceBook(state["evidence"])
    result = run(book, hold_finished)
    with _session() as session:
        query = (
            select(AgentExecution)
            .where(AgentExecution.investigation_id == state["alert"].investigation_id)
            .order_by(AgentExecution.created_at)
        )
        for row in session.scalars(query):
            if row.id not in before:
                emit(_model_call(agent, row))
    for e in held:
        emit(e)
    return result, book.items


def triage_node(state: InvestigationState, config: RunnableConfig) -> dict:
    result, evidence = _run_agent(
        AgentName.RISK_TRIAGE,
        state,
        config,
        lambda book, emit: run_triage(state["alert"], book, emit),
    )
    return {"triage": result, "evidence": evidence}


def behavioral_node(state: InvestigationState, config: RunnableConfig) -> dict:
    result, evidence = _run_agent(
        AgentName.BEHAVIORAL,
        state,
        config,
        lambda book, emit: run_behavioral(state["alert"], book, emit),
    )
    return {"behavioral": result, "evidence": evidence}


def policy_node(state: InvestigationState, config: RunnableConfig) -> dict:
    result, evidence = _run_agent(
        AgentName.EVIDENCE_POLICY,
        state,
        config,
        lambda book, emit: run_policy(state["alert"], state["triage"], book, emit),
    )
    return {"policy": result, "evidence": evidence}


def decision_node(state: InvestigationState, config: RunnableConfig) -> dict:
    analyses = Analyses(
        triage=state["triage"], behavioral=state["behavioral"], policy=state["policy"]
    )
    report, evidence = _run_agent(
        AgentName.DECISION_REVIEW,
        state,
        config,
        lambda book, emit: run_decision(state["alert"], analyses, book, emit),
    )
    return {"report": report, "evidence": evidence}


def _build() -> StateGraph:
    graph = StateGraph(InvestigationState)
    graph.add_node("risk_triage", triage_node)
    graph.add_node("behavioral", behavioral_node)
    graph.add_node("evidence_policy", policy_node)
    graph.add_node("decision_review", decision_node)
    graph.add_edge(START, "risk_triage")
    graph.add_edge("risk_triage", "behavioral")
    graph.add_edge("behavioral", "evidence_policy")
    graph.add_edge("evidence_policy", "decision_review")
    graph.add_edge("decision_review", END)  # the approval pause: the analyst decides
    return graph


GRAPH = _build().compile()


def run_investigation(
    alert: AlertContext, emit: Callable[[AgentEvent], None]
) -> InvestigationReport:
    """docs/api_contracts.md section 5. Raises only on bugs; PR-06 then marks it agent_error."""
    initial: InvestigationState = {
        "alert": alert,
        "evidence": [],
        "triage": None,
        "behavioral": None,
        "policy": None,
        "report": None,
    }
    state = GRAPH.invoke(initial, config={"configurable": {"emit": emit}})
    if state["report"] is None:
        raise RuntimeError("the graph ended without a report")
    return state["report"]

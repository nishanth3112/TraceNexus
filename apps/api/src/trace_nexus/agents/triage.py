"""Risk Triage: gathers the core evidence with tools, then a short triage (task=triage)."""

from trace_nexus.agents.common import (
    Emit,
    alert_block,
    call_context,
    cited,
    counterparty,
    event,
    finished,
    messages,
    use_tool,
)
from trace_nexus.agents.evidence import EvidenceBook
from trace_nexus.agents.schemas import TriageResult
from trace_nexus.llm.gateway import GatewayError, complete
from trace_nexus.schemas.enums import AgentName, EventType, Task
from trace_nexus.schemas.shared import AlertContext
from trace_nexus.tools import address_history, list_hits, risk_score
from trace_nexus.tools.findings import Finding
from trace_nexus.tools.list_hits import hit_finding
from trace_nexus.tools.risk_score import risk_finding
from trace_nexus.tools.transfer_lookup import transaction_finding

AGENT = AgentName.RISK_TRIAGE
INSTRUCTIONS = (
    "You are the Risk Triage agent. From the alert and the evidence, assess the risk band (low, "
    "medium or high), summarize the alert in at most 3 sentences, and give 1 to 4 claims, each "
    "citing evidence IDs. A list hit outweighs a model score; a model score alone is never proof."
)


def gather(alert: AlertContext, book: EvidenceBook, emit: Emit) -> None:
    """The transfer, the alert-time score and list hits, current list hits and the history."""
    book.add([transaction_finding(alert.transaction)])
    if alert.address_risk:
        risk = alert.address_risk
        book.add([risk_finding(risk), *(hit_finding(hit) for hit in risk.list_hits)])
    use_tool(book, emit, AGENT, list_hits.TOOL, address=alert.address)
    use_tool(book, emit, AGENT, list_hits.TOOL, address=counterparty(alert))
    use_tool(book, emit, AGENT, address_history.TOOL, address=alert.address)
    if alert.address_risk:
        return
    scored, _ = use_tool(book, emit, AGENT, risk_score.TOOL, address=alert.address)
    if not scored:
        summary = f"No ML risk score is available for {alert.address}; none is estimated."
        book.add([Finding(kind="model_score", summary=summary, source="model:unavailable")])


def run_triage(alert: AlertContext, book: EvidenceBook, emit: Emit) -> TriageResult | None:
    """The triage, or None when every model call failed (the agent reports it unavailable)."""
    event(emit, EventType.AGENT_STARTED, AGENT, "Triaging alert")
    gather(alert, book, emit)
    prompt = messages(INSTRUCTIONS, alert_block(alert), book.render())
    try:
        result = cited(complete(Task.TRIAGE, prompt, TriageResult, call_context(alert)), book)
    except GatewayError as exc:
        finished(emit, AGENT, "Triage unavailable: model calls failed", exc.code)
        return None
    finished(emit, AGENT, result.summary)
    return result

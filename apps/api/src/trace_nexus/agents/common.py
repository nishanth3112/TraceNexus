"""What every agent does the same way: events, tool calls, prompts and the call context."""

from collections.abc import Callable
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from trace_nexus.agents.evidence import EvidenceBook, check_citations
from trace_nexus.agents.prompts import RULES, data_block
from trace_nexus.schemas.enums import AgentName, EventType
from trace_nexus.schemas.shared import AgentEvent, AlertContext, CallContext, Evidence
from trace_nexus.tools.findings import call_tool

Emit = Callable[[AgentEvent], None]


def event(emit: Emit, type_: EventType, agent: AgentName, message: str, **data: Any) -> None:
    emit(AgentEvent(type=type_, agent=agent, message=message, data=data))


def finished(
    emit: Emit, agent: AgentName, message: str, error_code: str | None = None, **data: Any
) -> None:
    status = {"status": "unavailable", "error_code": error_code} if error_code else {"status": "ok"}
    event(emit, EventType.AGENT_FINISHED, agent, message, **status, **data)


def use_tool(
    book: EvidenceBook, emit: Emit, agent: AgentName, tool: StructuredTool, **args: Any
) -> tuple[list[Evidence], str]:
    """Run a tool, add its findings to the evidence book and report a tool_call event.

    Returns the evidence and the text to show a model: the evidence with IDs, or the tool's own
    message when it found nothing. A failed tool's message also goes in the event, so the
    timeline shows it.
    """
    text, findings, failed = call_tool(tool, **args)
    evidence = book.add(findings)
    ids = [e.id for e in evidence]
    message = f"{tool.name}: {text}" if failed else f"{tool.name}: {len(ids)} finding(s)"
    event(emit, EventType.TOOL_CALL, agent, message, tool=tool.name, evidence_ids=ids)
    return evidence, (book.render(evidence) if evidence else text)


def call_context(alert: AlertContext) -> CallContext:
    band = alert.address_risk.band if alert.address_risk else None
    return CallContext(investigation_id=alert.investigation_id, risk_band=band)


def counterparty(alert: AlertContext) -> str:
    tx = alert.transaction
    return tx.from_address if tx.to_address == alert.address else tx.to_address


def alert_block(alert: AlertContext) -> str:
    risk = alert.address_risk
    band = f"{risk.band} (score {risk.score:.2f})" if risk else "no model score available"
    return data_block(
        "alert",
        f"Flagged address: {alert.address}\nCounterparty: {counterparty(alert)}\n"
        f"Alert reasons: {', '.join(alert.reasons)}\nML band at alert time: {band}",
    )


def messages(instructions: str, *blocks: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": f"{RULES}\n\n{instructions}"},
        {"role": "user", "content": "\n\n".join(blocks)},
    ]


def cited[T: BaseModel](result: T, book: EvidenceBook) -> T:
    """`result` with its claims passed through the citation check."""
    return result.model_copy(update={"claims": check_citations(result.claims, book.ids)})  # type: ignore[attr-defined]

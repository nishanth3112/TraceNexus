"""Behavioral Investigation: a one-agent CrewAI crew with tools, its LLM the gateway wrapper.

The crew is capped: max_iter=3 (CrewAI then forces one final-answer call) and the wrapper's own
limit of 4 gateway calls. Delegation, planning, memory and reasoning are off, so nothing else calls
the model. Tool findings join the evidence book, so the crew's claims can cite them.
"""

import json
from typing import Any

from crewai import Agent, Crew, Process
from crewai import Task as CrewTask
from crewai.tools import BaseTool
from langchain_core.tools import StructuredTool
from pydantic import ConfigDict, ValidationError

from trace_nexus.agents.common import (
    Emit,
    alert_block,
    call_context,
    cited,
    event,
    finished,
    use_tool,
)
from trace_nexus.agents.crew_llm import GatewayLLM
from trace_nexus.agents.evidence import EvidenceBook
from trace_nexus.agents.prompts import RULES
from trace_nexus.agents.schemas import BehavioralResult
from trace_nexus.schemas.enums import AgentName, EventType
from trace_nexus.schemas.shared import AlertContext
from trace_nexus.tools import address_history, transfer_lookup

AGENT = AgentName.BEHAVIORAL
MAX_ITER = 3
TASK = (
    "Investigate how funds moved through the flagged address. Look for fan-out to new addresses, "
    "peel chains, zero-value poisoning transfers and links to the counterparty. Use the tools for "
    "facts you need; each tool result lists evidence IDs you can cite.\n\n{alert}\n\n{evidence}"
)
EXPECTED = (
    'Only a JSON object: {"summary": "at most 3 sentences", "claims": [{"text": "one fact", '
    '"evidence_ids": ["E1"]}]} with 1 to 5 claims, each citing evidence IDs from the evidence '
    "list or tool results."
)


class _CrewTool(BaseTool):
    """A LangChain tool from tools/, run for the crew; its findings join the evidence book."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    tool: StructuredTool
    book: EvidenceBook
    emit: Any

    def _run(self, **kwargs: Any) -> str:
        return use_tool(self.book, self.emit, AGENT, self.tool, **kwargs)[1]


def _crew_tool(tool: StructuredTool, book: EvidenceBook, emit: Emit) -> _CrewTool:
    return _CrewTool(
        name=tool.name,
        description=tool.description,
        args_schema=tool.args_schema,
        tool=tool,
        book=book,
        emit=emit,
    )


def _parse(raw: str) -> BehavioralResult:
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0:
        raise ValueError("no JSON object in the crew's answer")
    return BehavioralResult.model_validate(json.loads(raw[start : end + 1]))


def run_behavioral(alert: AlertContext, book: EvidenceBook, emit: Emit) -> BehavioralResult | None:
    event(emit, EventType.AGENT_STARTED, AGENT, "Investigating transfer behavior")
    llm = GatewayLLM(ctx=call_context(alert))
    tools = [_crew_tool(t, book, emit) for t in (address_history.TOOL, transfer_lookup.TOOL)]
    agent = Agent(
        role="Behavioral investigator",
        goal="Find laundering and scam patterns in the flagged address's transfers, with evidence.",
        backstory=RULES,
        llm=llm,
        tools=tools,
        max_iter=MAX_ITER,
        max_rpm=10,  # paces bursts; the totals are capped by max_iter and the wrapper
        max_retry_limit=0,
        allow_delegation=False,
        respect_context_window=False,
        reasoning=False,
        memory=False,
        verbose=False,
    )
    task = CrewTask(
        description=TASK.format(alert=alert_block(alert), evidence=book.render()),
        expected_output=EXPECTED,
        agent=agent,
    )
    crew = Crew(
        agents=[agent],
        tasks=[task],
        process=Process.sequential,
        memory=False,
        planning=False,
        verbose=False,
    )
    raw = str(crew.kickoff().raw)
    if llm.error_code:
        finished(
            emit, AGENT, "Behavioral analysis unavailable: model calls stopped", llm.error_code
        )
        return None
    try:
        result = cited(_parse(raw), book)
    except (ValueError, ValidationError):
        finished(emit, AGENT, "Behavioral analysis unavailable: no valid answer", "invalid_output")
        return None
    finished(emit, AGENT, result.summary)
    return result

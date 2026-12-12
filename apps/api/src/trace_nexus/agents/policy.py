"""Evidence & Policy: retrieves knowledge base chunks, then a cited policy summary (task=policy)."""

from trace_nexus.agents.common import (
    Emit,
    alert_block,
    call_context,
    cited,
    event,
    finished,
    messages,
)
from trace_nexus.agents.evidence import EvidenceBook
from trace_nexus.agents.schemas import PolicyResult, TriageResult
from trace_nexus.llm.embeddings import EmbeddingError
from trace_nexus.llm.gateway import GatewayError, complete
from trace_nexus.rag import knowledge
from trace_nexus.schemas.enums import AgentName, EventType, Task
from trace_nexus.schemas.shared import AlertContext
from trace_nexus.tools.findings import Finding

AGENT = AgentName.EVIDENCE_POLICY
TOP_K = 4
QUERY_BY_REASON = {
    "sanctioned_counterparty": "sanctions screening SDN list blocking reporting virtual currency",
    "scam_counterparty": "wallet drainer phishing address poisoning scam list",
    "ml_high_risk": "ML risk score limitations false positives escalation",
}
INSTRUCTIONS = (
    "You are the Evidence & Policy agent. Using the policy excerpts in the evidence (kind "
    "policy_chunk), explain which obligations and playbook steps apply to this alert. Give a "
    "summary and 1 to 4 claims, each citing evidence IDs, including the policy_chunk IDs you "
    "rely on. Team-written playbooks are not official guidance: never present them as law."
)


def _query(alert: AlertContext, triage: TriageResult | None) -> str:
    parts = [QUERY_BY_REASON.get(reason, reason) for reason in alert.reasons]
    return " ".join(parts + ([triage.summary] if triage else []))


def run_policy(
    alert: AlertContext, triage: TriageResult | None, book: EvidenceBook, emit: Emit
) -> PolicyResult | None:
    event(emit, EventType.AGENT_STARTED, AGENT, "Searching the knowledge base")
    try:
        chunks = knowledge.search(_query(alert, triage), k=TOP_K)
    except EmbeddingError as exc:
        finished(emit, AGENT, f"Knowledge base search failed: {exc}", "embedding_error")
        return None
    evidence = book.add(
        [
            Finding(kind="policy_chunk", summary=c.content, source=c.source, url=c.url)
            for c in chunks
        ]
    )
    ids = [e.id for e in evidence]
    event(
        emit,
        EventType.TOOL_CALL,
        AGENT,
        f"knowledge_search: {len(ids)} excerpt(s)",
        tool="knowledge_search",
        evidence_ids=ids,
    )
    if not chunks:
        finished(
            emit,
            AGENT,
            "No knowledge base excerpts found; is the knowledge base ingested?",
            "no_knowledge",
        )
        return None
    prompt = messages(INSTRUCTIONS, alert_block(alert), book.render())
    try:
        result = cited(complete(Task.POLICY, prompt, PolicyResult, call_context(alert)), book)
    except GatewayError as exc:
        finished(emit, AGENT, "Policy summary unavailable: model calls failed", exc.code)
        return None
    finished(emit, AGENT, result.summary)
    return result

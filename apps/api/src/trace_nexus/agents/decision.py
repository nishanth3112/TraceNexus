"""Decision & Review: the recommendation (task=decision), a citation check, and the report.

The citation check is code, not a model: unknown evidence IDs are dropped, then claims left
citing nothing. If no claim survives, the recommendation becomes insufficient_evidence. An alert
raised by a list hit is never monitored or closed: code raises either to escalate and says so. If
the decision call itself fails, the report is insufficient_evidence with all gathered evidence.
"""

from trace_nexus.agents.common import Emit, alert_block, call_context, event, finished, messages
from trace_nexus.agents.evidence import EvidenceBook, check_citations
from trace_nexus.agents.prompts import data_block
from trace_nexus.agents.schemas import Analyses, DecisionResult
from trace_nexus.llm.gateway import GatewayError, complete
from trace_nexus.schemas.enums import (
    AgentName,
    AlertReason,
    EventType,
    Recommendation,
    RiskBand,
    Task,
)
from trace_nexus.schemas.shared import AlertContext, InvestigationReport

AGENT = AgentName.DECISION_REVIEW
INSTRUCTIONS = (
    "You are the Decision & Review agent. Weigh the evidence and the other agents' analyses and "
    "recommend one of: escalate (a human should review for blocking or reporting: an exact list "
    "match, or evidence of theft or fraud), monitor (one weak or unconfirmed signal), close (a "
    "known false-positive pattern and nothing else), insufficient_evidence (key evidence is "
    "missing or conflicting). Give the risk band you assess, a summary of at most 3 sentences, "
    "and up to 6 claims, each citing evidence IDs. You recommend; the analyst decides. If the "
    "alert reasons include sanctioned_counterparty or scam_counterparty, never monitor or close: "
    "recommend escalate (or insufficient_evidence), even if a playbook or a low score suggests "
    "otherwise. Whether the list entry is a mistake is the analyst's call."
)
LIST_HIT_REASONS = (AlertReason.SANCTIONED_COUNTERPARTY, AlertReason.SCAM_COUNTERPARTY)


def _analyses_block(analyses: Analyses) -> str:
    lines = []
    for name, result in (
        ("triage", analyses.triage),
        ("behavioral", analyses.behavioral),
        ("policy", analyses.policy),
    ):
        if result is None:
            lines.append(f"{name}: unavailable (its model calls failed or found nothing)")
            continue
        claims = "; ".join(f"{c.text} [{', '.join(c.evidence_ids)}]" for c in result.claims)
        lines.append(f"{name}: {result.summary} Claims: {claims or 'none'}")
    return data_block("analyses", "\n".join(lines))


def _fallback_band(alert: AlertContext, analyses: Analyses) -> RiskBand:
    """For a report without a decision: the triage band, the ML band, else medium (unassessed)."""
    if analyses.triage:
        return analyses.triage.risk_band
    return alert.address_risk.band if alert.address_risk else RiskBand.MEDIUM


def run_decision(
    alert: AlertContext, analyses: Analyses, book: EvidenceBook, emit: Emit
) -> InvestigationReport:
    event(emit, EventType.AGENT_STARTED, AGENT, "Reviewing the evidence")
    prompt = messages(INSTRUCTIONS, alert_block(alert), book.render(), _analyses_block(analyses))
    try:
        result = complete(Task.DECISION, prompt, DecisionResult, call_context(alert))
    except GatewayError as exc:
        finished(emit, AGENT, "Decision unavailable: model calls failed", exc.code)
        return InvestigationReport(
            recommendation=Recommendation.INSUFFICIENT_EVIDENCE,
            risk_band=_fallback_band(alert, analyses),
            summary=f"The decision model could not be reached ({exc.code}), so no recommendation "
            "was made. The evidence gathered is attached for the analyst.",
            claims=[],
            evidence=book.items,
        )
    claims = check_citations(result.claims, book.ids)
    cited_before = sum(len(c.evidence_ids) for c in result.claims)
    ids_dropped = cited_before - sum(len(c.evidence_ids) for c in claims)
    recommendation, summary = result.recommendation, result.summary
    if not claims and recommendation != Recommendation.INSUFFICIENT_EVIDENCE:
        recommendation = Recommendation.INSUFFICIENT_EVIDENCE
        summary = (
            f"No claim cited evidence that exists, so the recommendation is withheld. {summary}"
        )
    list_hit = next((r for r in LIST_HIT_REASONS if r in alert.reasons), None)
    list_hit_escalated = list_hit is not None and recommendation in (
        Recommendation.MONITOR,
        Recommendation.CLOSE,
    )
    if list_hit_escalated:
        summary = (
            f"Raised from {recommendation} to escalate: the alert reason {list_hit} is a list hit, "
            f"which is never monitored or closed. {summary}"
        )
        recommendation = Recommendation.ESCALATE
    claims_dropped = len(result.claims) - len(claims)
    finished(
        emit,
        AGENT,
        summary,
        claims_dropped=claims_dropped,
        ids_dropped=ids_dropped,
        list_hit_escalated=list_hit_escalated,
    )
    return InvestigationReport(
        recommendation=recommendation,
        risk_band=result.risk_band,
        summary=summary,
        claims=claims,
        evidence=book.items,
    )

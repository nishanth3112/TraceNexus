"""LLM_MODE=mock answers for the agents' schemas, citing evidence IDs that are in the prompt.

Registered with the gateway's register_mock, so a mock run produces a realistic report whose
citations resolve. Each factory reads the "[E3] (list_hit) ..." lines from the prompt.
"""

import json
import re

from trace_nexus.agents.schemas import AgentText, DecisionResult, PolicyResult, TriageResult
from trace_nexus.llm.mock import register_mock
from trace_nexus.schemas.enums import Recommendation, RiskBand
from trace_nexus.schemas.shared import ChatAnswer, Claim

EVIDENCE_LINE = re.compile(r"\[(E\d+)\] \((\w+)\)")


def _evidence(messages: list[dict[str, str]]) -> dict[str, list[str]]:
    """Evidence IDs in the prompt, by kind, in order."""
    by_kind: dict[str, list[str]] = {}
    for message in messages:
        for evidence_id, kind in EVIDENCE_LINE.findall(message["content"]):
            if evidence_id not in by_kind.setdefault(kind, []):
                by_kind[kind].append(evidence_id)
    return by_kind


def _first(by_kind: dict[str, list[str]], *kinds: str) -> list[str]:
    """The first ID of the first kind present (there is always a transaction)."""
    return next(([by_kind[k][0]] for k in kinds if by_kind.get(k)), ["E1"])


def triage(messages: list[dict[str, str]]) -> TriageResult:
    found = _evidence(messages)
    listed = bool(found.get("list_hit"))
    return TriageResult(
        risk_band=RiskBand.HIGH if listed else RiskBand.MEDIUM,
        summary="(mock) The flagged address "
        + ("is on a list snapshot." if listed else "has no list hit."),
        claims=[
            Claim(
                text="(mock) The alert's strongest signal.",
                evidence_ids=_first(found, "list_hit", "model_score", "transaction"),
            )
        ],
    )


def behavioral(messages: list[dict[str, str]]) -> AgentText:
    found = _evidence(messages)
    answer = {
        "summary": "(mock) Funds moved on from the flagged address soon after it received them.",
        "claims": [
            {
                "text": "(mock) The address history shows the movement.",
                "evidence_ids": _first(found, "address", "transaction"),
            }
        ],
    }
    return AgentText(text=f"Thought: (mock) I have enough.\nFinal Answer: {json.dumps(answer)}")


def policy(messages: list[dict[str, str]]) -> PolicyResult:
    found = _evidence(messages)
    return PolicyResult(
        summary="(mock) The retrieved guidance applies to this alert.",
        claims=[
            Claim(
                text="(mock) What the guidance says.",
                evidence_ids=_first(found, "policy_chunk", "transaction"),
            )
        ],
    )


def decision(messages: list[dict[str, str]]) -> DecisionResult:
    found = _evidence(messages)
    listed = bool(found.get("list_hit"))
    claims = [
        Claim(text=f"(mock) Evidence of kind {kind}.", evidence_ids=[found[kind][0]])
        for kind in ("list_hit", "transaction", "policy_chunk")
        if found.get(kind)
    ]
    return DecisionResult(
        recommendation=Recommendation.ESCALATE if listed else Recommendation.MONITOR,
        risk_band=RiskBand.HIGH if listed else RiskBand.MEDIUM,
        summary="(mock) Recommendation drafted from the cited evidence.",
        claims=claims,
    )


def chat(messages: list[dict[str, str]]) -> ChatAnswer:
    found = _evidence(messages)
    cited = _first(found, "list_hit", "transaction")
    return ChatAnswer(
        answer=f"(mock) The evidence that answers this is {cited[0]}.", evidence_ids=cited
    )


def register() -> None:
    register_mock(TriageResult, triage)
    register_mock(AgentText, behavioral)
    register_mock(PolicyResult, policy)
    register_mock(DecisionResult, decision)
    register_mock(ChatAnswer, chat)

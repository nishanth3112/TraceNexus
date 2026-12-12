"""What each agent's model call must return. Every claim cites evidence IDs (Claim, section 3)."""

from pydantic import BaseModel, Field

from trace_nexus.schemas.enums import Recommendation, RiskBand
from trace_nexus.schemas.shared import Claim


class TriageResult(BaseModel):
    risk_band: RiskBand
    summary: str = Field(max_length=600)
    claims: list[Claim] = Field(min_length=1, max_length=4)


class BehavioralResult(BaseModel):
    summary: str = Field(max_length=800)
    claims: list[Claim] = Field(min_length=1, max_length=5)


class PolicyResult(BaseModel):
    summary: str = Field(max_length=800)
    claims: list[Claim] = Field(min_length=1, max_length=4)


class DecisionResult(BaseModel):
    recommendation: Recommendation
    risk_band: RiskBand
    summary: str = Field(max_length=800)
    claims: list[Claim] = Field(max_length=6)  # may be empty for insufficient_evidence


class AgentText(BaseModel):
    """The CrewAI wrapper's schema: free text (a ReAct step or the final answer)."""

    text: str


class Analyses(BaseModel):
    """What the first three agents produced; None where an agent was unavailable."""

    triage: TriageResult | None = None
    behavioral: BehavioralResult | None = None
    policy: PolicyResult | None = None

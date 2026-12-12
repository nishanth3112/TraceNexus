from enum import StrEnum


class InvestigationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_REVIEW = "awaiting_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"


class Recommendation(StrEnum):
    ESCALATE = "escalate"
    MONITOR = "monitor"
    CLOSE = "close"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class RiskBand(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class AlertReason(StrEnum):
    SANCTIONED_COUNTERPARTY = "sanctioned_counterparty"
    SCAM_COUNTERPARTY = "scam_counterparty"
    ML_HIGH_RISK = "ml_high_risk"


class AgentName(StrEnum):
    RISK_TRIAGE = "risk_triage"
    BEHAVIORAL = "behavioral"
    EVIDENCE_POLICY = "evidence_policy"
    DECISION_REVIEW = "decision_review"


class EvidenceKind(StrEnum):
    TRANSACTION = "transaction"
    ADDRESS = "address"
    LIST_HIT = "list_hit"
    MODEL_SCORE = "model_score"
    POLICY_CHUNK = "policy_chunk"


class Token(StrEnum):
    ETH = "ETH"
    USDT = "USDT"
    USDC = "USDC"


class ListName(StrEnum):
    OFAC_SDN = "ofac_sdn"
    SCAMSNIFFER = "scamsniffer"


class Role(StrEnum):
    ANALYST = "analyst"
    VIEWER = "viewer"


class DecisionChoice(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class EventType(StrEnum):
    STATUS_CHANGED = "status_changed"
    AGENT_STARTED = "agent_started"
    AGENT_FINISHED = "agent_finished"
    TOOL_CALL = "tool_call"
    MODEL_CALL = "model_call"


class ChatRole(StrEnum):
    ANALYST = "analyst"
    ASSISTANT = "assistant"


class AuditAction(StrEnum):
    INVESTIGATION_CREATED = "investigation_created"
    CHAT_MESSAGE = "chat_message"
    DECISION_RECORDED = "decision_recorded"
    INVESTIGATION_FAILED = "investigation_failed"


class Task(StrEnum):
    CHAT = "chat"
    TRIAGE = "triage"
    BEHAVIORAL = "behavioral"
    POLICY = "policy"
    DECISION = "decision"

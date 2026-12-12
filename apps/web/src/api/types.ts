// Types mirror docs/api_contracts.md (frozen). Keep field names snake_case to match the wire format.

export type InvestigationStatus =
  'queued' | 'running' | 'awaiting_review' | 'approved' | 'rejected' | 'failed'
export type RiskBand = 'low' | 'medium' | 'high'
export type AlertReason = 'sanctioned_counterparty' | 'scam_counterparty' | 'ml_high_risk'
export type Token = 'ETH' | 'USDT' | 'USDC'
export type ListName = 'ofac_sdn' | 'scamsniffer'
export type IngestionMode = 'live' | 'replay'

export interface Page<T> {
  items: T[]
  next_cursor: string | null
}

export interface Transaction {
  id: string
  tx_hash: string
  log_index: number | null
  block_number: number
  block_time: string
  from_address: string
  to_address: string
  token: Token
  value: string
  decimals: number
  value_usd: number | null
  alert_id: string | null
}

export interface ListHit {
  address: string
  list: ListName
  label: string | null
  list_date: string
}

export interface RiskFactor {
  feature: string
  value: number
  contribution: number
  description: string
}

export interface AddressRisk {
  address: string
  score: number
  band: RiskBand
  top_factors: RiskFactor[]
  list_hits: ListHit[]
  model_version: string
  scored_at: string
}

export interface Alert {
  id: string
  created_at: string
  transaction_id: string
  tx_hash: string
  address: string
  reasons: AlertReason[]
  risk_score: number | null // null until the address is scored (PR-01)
  risk_band: RiskBand | null
  value_usd: number | null
  investigation_id: string | null
  investigation_status: InvestigationStatus | null
}

export interface AlertDetail extends Alert {
  transaction: Transaction
  address_risk: AddressRisk | null // null until the address is scored
}

export interface DashboardSummary {
  window_hours: number
  transactions_ingested: number
  alerts_open: number
  alerts_by_reason: Record<AlertReason, number>
  alerts_by_band: Record<RiskBand, number>
  investigations_by_status: Record<InvestigationStatus, number>
  last_ingested_at: string | null
  ingestion_mode: IngestionMode
}

export interface TransactionFilters {
  token?: Token
  address?: string
  flagged?: boolean
  min_usd?: number
}

export interface AlertFilters {
  reason?: AlertReason
  band?: RiskBand
  open?: boolean
}

export interface ApiErrorBody {
  error: { code: string; message: string }
}

// --- Investigations, events, chat, decision, audit, auth (contract sections 2, 3, 4.3-4.8) ---

export type Recommendation = 'escalate' | 'monitor' | 'close' | 'insufficient_evidence'
export type AgentName = 'risk_triage' | 'behavioral' | 'evidence_policy' | 'decision_review'
export type EvidenceKind = 'transaction' | 'address' | 'list_hit' | 'model_score' | 'policy_chunk'
export type Role = 'analyst' | 'viewer'
export type DecisionChoice = 'approve' | 'reject'
export type EventType =
  'status_changed' | 'agent_started' | 'agent_finished' | 'tool_call' | 'model_call'
export type ChatRole = 'analyst' | 'assistant'
export type AuditAction =
  'investigation_created' | 'chat_message' | 'decision_recorded' | 'investigation_failed'

export interface Evidence {
  id: string
  kind: EvidenceKind
  summary: string
  source: string
  url: string | null
}

export interface Claim {
  text: string
  evidence_ids: string[]
}

export interface InvestigationReport {
  recommendation: Recommendation
  risk_band: RiskBand
  summary: string
  claims: Claim[]
  evidence: Evidence[]
}

export interface InvestigationEvent {
  seq: number
  type: EventType
  agent: AgentName | null
  message: string
  data: Record<string, unknown>
  created_at: string
}

export interface EventsPage {
  items: InvestigationEvent[]
  status: InvestigationStatus
}

export interface ChatMessage {
  role: ChatRole
  content: string
  evidence_ids: string[]
}

export interface ChatAnswer {
  answer: string
  evidence_ids: string[]
}

export interface Decision {
  decision: DecisionChoice
  note: string | null
  decided_by: string
  decided_at: string
}

export interface DecisionResult extends Decision {
  investigation_id: string
  status: InvestigationStatus
}

export interface Investigation {
  id: string
  alert_id: string
  status: InvestigationStatus
  created_by: string
  created_at: string
  updated_at: string
  error: { code: string; message: string } | null
  report: InvestigationReport | null
  chat: ChatMessage[]
  decision: Decision | null
}

export interface InvestigationCreated {
  id: string
  alert_id: string
  status: InvestigationStatus
  created_at: string
}

export interface AuditEntry {
  id: string
  action: AuditAction
  actor: string
  role: Role | null
  detail: string
  created_at: string
}

export interface Session {
  access_token: string
  token_type: 'bearer'
  username: string
  role: Role
  expires_at: string
}

// Section 4.9 (PR-06 serves it from PR-04's agent_executions and PR-09's saved eval run).
export interface ModelUsage {
  model: string
  provider: string
  calls: number
  input_tokens: number
  output_tokens: number
  cost_usd: number
  avg_latency_ms: number
  errors: number
}

export interface EvalSetupResult {
  setup: string // rules_ml | agents_routed | agents_single
  accuracy: number
  citation_rate: number | null // null for setups without citations
  avg_cost_usd: number
  avg_latency_ms: number
}

export interface IntelligenceSummary {
  total_calls: number
  total_cost_usd: number
  fallback_rate: number
  models: ModelUsage[]
  routing_reasons: { reason: string; calls: number }[]
  latest_eval: { run_at: string; scenario_count: number; setups: EvalSetupResult[] } | null
}

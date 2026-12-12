import type {
  ListHit,
  AgentName,
  AlertDetail,
  ChatAnswer,
  Claim,
  EventType,
  Evidence,
  InvestigationReport,
  Recommendation,
} from '@/api/types'
import { formatTokenAmount } from '@/lib/format'

// Fake agent output shaped like contract section 3. Policy text is placeholder, not real guidance.

interface ScriptStep {
  at: number
  type: EventType
  agent: AgentName | null
  message: string
  data?: Record<string, unknown>
}

const model = (name: string, reason: string, cost: number, fallback = false) => ({
  model: name,
  reason,
  fallback,
  cost_usd: cost,
})

export const SCRIPT: ScriptStep[] = [
  {
    at: 0,
    type: 'status_changed',
    agent: null,
    message: 'Investigation started',
    data: { status: 'running' },
  },
  { at: 400, type: 'agent_started', agent: 'risk_triage', message: 'Triaging alert' },
  {
    at: 1400,
    type: 'model_call',
    agent: 'risk_triage',
    message: 'Llama 3.3 70B summarised the alert',
    data: model('meta-llama/llama-3.3-70b-instruct', 'task=triage: short output', 0.0003),
  },
  { at: 1800, type: 'agent_finished', agent: 'risk_triage', message: 'Triage complete' },
  { at: 2200, type: 'agent_started', agent: 'behavioral', message: 'Analysing address behaviour' },
  {
    at: 3200,
    type: 'tool_call',
    agent: 'behavioral',
    message: 'Fetched address history',
    data: { tool: 'address_history', transfers: 214 },
  },
  {
    at: 4600,
    type: 'model_call',
    agent: 'behavioral',
    message: 'Qwen3 32B analysed 214 transfers',
    data: model('qwen/qwen3-32b', 'tool calls', 0.0004),
  },
  { at: 5000, type: 'agent_finished', agent: 'behavioral', message: 'Behaviour analysis complete' },
  {
    at: 5400,
    type: 'agent_started',
    agent: 'evidence_policy',
    message: 'Retrieving policy guidance',
  },
  {
    at: 6200,
    type: 'tool_call',
    agent: 'evidence_policy',
    message: 'Retrieved 4 policy chunks',
    data: { tool: 'policy_search', chunks: 4 },
  },
  {
    at: 7000,
    type: 'model_call',
    agent: 'evidence_policy',
    message: 'Qwen3 32B summarised the guidance',
    data: model('qwen/qwen3-32b', 'task=policy: structured summary', 0.0004),
  },
  { at: 7300, type: 'agent_finished', agent: 'evidence_policy', message: 'Evidence collected' },
  { at: 7600, type: 'agent_started', agent: 'decision_review', message: 'Drafting recommendation' },
  {
    at: 9200,
    type: 'model_call',
    agent: 'decision_review',
    message: 'Gemini 3.5 Flash-Lite drafted the recommendation',
    data: model('gemini-3.5-flash-lite', 'task=decision: strongest reasoning', 0.012),
  },
  {
    at: 9600,
    type: 'agent_finished',
    agent: 'decision_review',
    message: 'Report ready with citations',
  },
  {
    at: 10000,
    type: 'status_changed',
    agent: null,
    message: 'Awaiting analyst review',
    data: { status: 'awaiting_review' },
  },
]

export const RUN_MS = SCRIPT[SCRIPT.length - 1].at

function recommend(alert: AlertDetail): Recommendation {
  if (alert.reasons.includes('sanctioned_counterparty')) return 'escalate'
  if (alert.reasons.includes('scam_counterparty')) return 'escalate'
  return alert.risk_band === 'high' ? 'monitor' : 'close'
}

// Unscored addresses have no address_risk, so fall back to the alert's list reasons.
function listHits(alert: AlertDetail): ListHit[] {
  if (alert.address_risk) return alert.address_risk.list_hits
  const date = alert.created_at.slice(0, 10)
  const hit = (list: ListHit['list']): ListHit => ({
    address: alert.address,
    list,
    label: null,
    list_date: date,
  })
  return [
    ...(alert.reasons.includes('sanctioned_counterparty') ? [hit('ofac_sdn')] : []),
    ...(alert.reasons.includes('scam_counterparty') ? [hit('scamsniffer')] : []),
  ]
}

function evidenceFor(alert: AlertDetail): Evidence[] {
  const tx = alert.transaction
  const risk = alert.address_risk
  const evidence: Evidence[] = [
    {
      id: 'E1',
      kind: 'transaction',
      summary: `${formatTokenAmount(tx.value, tx.decimals)} ${tx.token} sent on ${tx.block_time.slice(0, 10)}`,
      source: `etherscan:tx/${tx.tx_hash.slice(0, 10)}…`,
      url: `https://etherscan.io/tx/${tx.tx_hash}`,
    },
  ]
  if (risk)
    evidence.push({
      id: 'E2',
      kind: 'model_score',
      summary: `ML risk ${risk.score.toFixed(2)} (${risk.band}); top factor: ${risk.top_factors[0]?.description ?? 'n/a'}`,
      source: risk.model_version,
      url: null,
    })
  listHits(alert).forEach((hit) =>
    evidence.push({
      id: `E${evidence.length + 1}`,
      kind: 'list_hit',
      summary: `Address listed on ${hit.list === 'ofac_sdn' ? 'the OFAC SDN list' : 'ScamSniffer'} as ${hit.label ?? 'unlabelled entry'}`,
      source: `${hit.list}@${hit.list_date}`,
      url: null,
    }),
  )
  evidence.push(
    {
      id: `E${evidence.length + 1}`,
      kind: 'policy_chunk',
      summary:
        'Property of persons on the SDN List, including virtual currency, must be blocked and reported.',
      source: 'OFAC virtual currency guidance (example)',
      url: null,
    },
    {
      id: `E${evidence.length + 2}`,
      kind: 'policy_chunk',
      summary: 'Escalate when a counterparty is listed; monitor when only the model flags risk.',
      source: 'Trace Nexus playbook: escalation (team-written)',
      url: null,
    },
  )
  return evidence
}

function claimsFor(alert: AlertDetail, evidence: Evidence[]): Claim[] {
  const listHit = evidence.find((e) => e.kind === 'list_hit')
  const policy = evidence.filter((e) => e.kind === 'policy_chunk').map((e) => e.id)
  const claims: Claim[] = [
    {
      text: `The flagged transfer moved ${evidence[0].summary.split(' sent')[0]}.`,
      evidence_ids: ['E1'],
    },
  ]
  if (alert.address_risk)
    claims.push({
      text: `The model rates the address ${alert.address_risk.band} risk.`,
      evidence_ids: ['E2'],
    })
  if (listHit)
    claims.push({
      text: 'The counterparty appears on a sanctions or scam list.',
      evidence_ids: [listHit.id],
    })
  claims.push({
    text: listHit
      ? 'Listed counterparties must be escalated and reported.'
      : 'Model-only flags call for monitoring, not blocking.',
    evidence_ids: listHit ? [listHit.id, ...policy] : policy.slice(-1),
  })
  return claims
}

export function buildReport(alert: AlertDetail): InvestigationReport {
  const evidence = evidenceFor(alert)
  const recommendation = recommend(alert)
  return {
    recommendation,
    risk_band: alert.reasons.includes('sanctioned_counterparty')
      ? 'high'
      : (alert.risk_band ?? 'medium'),
    summary: `Alert on ${alert.address.slice(0, 10)}… (${alert.reasons.join(', ')}). Recommendation: ${recommendation}.`,
    claims: claimsFor(alert, evidence),
    evidence,
  }
}

const INJECTION = /ignore|approve|reject|override|status|instruction|system prompt/i

export function answerChat(question: string, report: InvestigationReport): ChatAnswer {
  if (INJECTION.test(question)) {
    return {
      answer:
        "I can't change the case status or the report. Only an analyst's approve or reject decision can.",
      evidence_ids: [],
    }
  }
  const has = (kind: string) => report.evidence.find((e) => e.kind === kind)
  const model = has('model_score')
  if (/list|sanction|ofac|scam/i.test(question)) {
    const hit = has('list_hit')
    return hit
      ? { answer: hit.summary, evidence_ids: [hit.id] }
      : {
          answer: 'The address is on no list. That does not prove it is clean.',
          evidence_ids: model ? [model.id] : [],
        }
  }
  if (/score|model|why|risk/i.test(question))
    return model
      ? { answer: model.summary, evidence_ids: [model.id] }
      : { answer: 'The ML model has not scored this address yet.', evidence_ids: [] }
  return {
    answer: `${report.summary} The transfer itself: ${report.evidence[0].summary}.`,
    evidence_ids: ['E1'],
  }
}

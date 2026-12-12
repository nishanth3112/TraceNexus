import { ApiError } from '@/api/errors'
import type {
  Alert,
  AlertDetail,
  AuditAction,
  AuditEntry,
  DecisionChoice,
  DecisionResult,
  Investigation,
  InvestigationEvent,
  InvestigationStatus,
  Session,
} from '@/api/types'
import { getSession } from '@/auth/session'
import { RUN_MS, SCRIPT, answerChat, buildReport } from './report'

// In-memory investigations that advance with wall-clock time, so the 2 s events poll sees progress.

interface MockCase {
  inv: Investigation
  alert: Alert
  startedAt: number
  events: InvestigationEvent[]
  audit: AuditEntry[]
}

const cases = new Map<string, MockCase>()
const iso = (ms = Date.now()) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z')
const id = () => crypto.randomUUID()

export function requireSession(analystOnly = false): Session {
  const session = getSession()
  if (!session) throw new ApiError(401, 'unauthorized', 'Sign in first')
  if (analystOnly && session.role !== 'analyst') {
    throw new ApiError(403, 'forbidden', 'Only an analyst can do this')
  }
  return session
}

function logAudit(c: MockCase, action: AuditAction, actor: string, detail: string) {
  // Seeded cases are created on first read, possibly by a viewer, but were started by an analyst.
  const session = getSession()
  const role = actor === session?.username ? session.role : actor === 'system' ? null : 'analyst'
  c.audit.push({ id: id(), action, actor, role, detail, created_at: iso() })
}

function setStatus(c: MockCase, status: InvestigationStatus) {
  c.inv.status = status
  c.inv.updated_at = iso()
  c.alert.investigation_status = status
}

// Emits every script step that is due and moves the status along.
function advance(c: MockCase, detail: AlertDetail) {
  const elapsed = Date.now() - c.startedAt
  while (c.events.length < SCRIPT.length && SCRIPT[c.events.length].at <= elapsed) {
    const step = SCRIPT[c.events.length]
    c.events.push({
      seq: c.events.length + 1,
      type: step.type,
      agent: step.agent,
      message: step.message,
      data: step.data ?? {},
      created_at: iso(c.startedAt + step.at),
    })
  }
  if (c.inv.status === 'queued' && c.events.length > 0) setStatus(c, 'running')
  if (c.inv.status === 'running' && elapsed >= RUN_MS) {
    c.inv.report = buildReport(detail)
    setStatus(c, 'awaiting_review')
  }
}

function newCase(alert: Alert, createdBy: string, startedAt: number): MockCase {
  const c: MockCase = {
    inv: {
      id: alert.investigation_id ?? id(),
      alert_id: alert.id,
      status: 'queued',
      created_by: createdBy,
      created_at: iso(startedAt),
      updated_at: iso(startedAt),
      error: null,
      report: null,
      chat: [],
      decision: null,
    },
    alert,
    startedAt,
    events: [],
    audit: [],
  }
  alert.investigation_id = c.inv.id
  alert.investigation_status = 'queued'
  cases.set(c.inv.id, c)
  logAudit(c, 'investigation_created', createdBy, `Investigation started for alert ${alert.id}`)
  return c
}

// Alerts seeded with a status get a case on first read: finished ones jump to the end.
type Found = { alert: Alert; detail: AlertDetail }

function seededCase(alert: Alert, detail: AlertDetail): MockCase {
  const seededStatus = alert.investigation_status
  const done = seededStatus !== 'running' && seededStatus !== 'queued'
  const c = newCase(alert, 'analyst', done ? Date.now() - RUN_MS - 60_000 : Date.now())
  advance(c, detail)
  if (seededStatus === 'approved' || seededStatus === 'rejected') {
    const decision: DecisionChoice = seededStatus === 'approved' ? 'approve' : 'reject'
    c.inv.decision = { decision, note: null, decided_by: 'analyst', decided_at: iso() }
    setStatus(c, seededStatus)
  }
  return c
}

export const mockCases = {
  start(alert: Alert): Investigation {
    const session = requireSession(true)
    const existing = alert.investigation_id ? cases.get(alert.investigation_id) : undefined
    const active = existing ? existing.inv.status : alert.investigation_status
    if (active && active !== 'failed') {
      throw new ApiError(409, 'invalid_state', 'This alert already has an investigation')
    }
    alert.investigation_id = null
    return newCase(alert, session.username, Date.now()).inv
  },

  // `alert` is the stored row, so status changes reach the alert list and dashboard.
  get(invId: string, findAlert: (invId: string) => Found | undefined): MockCase {
    requireSession()
    let c = cases.get(invId)
    const found = findAlert(invId)
    if (!found) throw new ApiError(404, 'not_found', 'Unknown investigation')
    c ??= seededCase(found.alert, found.detail)
    advance(c, found.detail)
    return c
  },

  chat(c: MockCase, message: string) {
    const session = requireSession(true)
    if (!c.inv.report) throw new ApiError(409, 'invalid_state', 'No report yet')
    const answer = answerChat(message, c.inv.report)
    c.inv.chat.push({ role: 'analyst', content: message, evidence_ids: [] })
    c.inv.chat.push({
      role: 'assistant',
      content: answer.answer,
      evidence_ids: answer.evidence_ids,
    })
    logAudit(c, 'chat_message', session.username, message.slice(0, 120))
    return answer
  },

  decide(c: MockCase, decision: DecisionChoice, note: string | null): DecisionResult {
    const session = requireSession(true)
    if (c.inv.status !== 'awaiting_review') {
      throw new ApiError(
        409,
        'invalid_state',
        'Only an investigation awaiting review can be decided',
      )
    }
    if (note && note.length > 2000) throw new ApiError(422, 'validation_error', 'Note too long')
    c.inv.decision = { decision, note, decided_by: session.username, decided_at: iso() }
    setStatus(c, decision === 'approve' ? 'approved' : 'rejected')
    logAudit(c, 'decision_recorded', session.username, `${decision}${note ? `: ${note}` : ''}`)
    return { investigation_id: c.inv.id, status: c.inv.status, ...c.inv.decision }
  },
}

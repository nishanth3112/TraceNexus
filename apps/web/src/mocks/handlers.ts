import type { Api, PageArgs } from '@/api/client'
import { ApiError } from '@/api/errors'
import type {
  AlertFilters,
  DashboardSummary,
  InvestigationStatus,
  Page,
  TransactionFilters,
} from '@/api/types'
import { addressRisk, alerts, lastIngestedAt, transactions } from './data'

const delay = <T>(value: T, ms = 250): Promise<T> =>
  new Promise((resolve) => setTimeout(() => resolve(value), ms))

function paginate<T>(items: T[], { limit = 50, cursor }: PageArgs): Page<T> {
  const start = cursor ? Number(cursor) : 0
  const end = start + Math.min(limit, 200)
  return { items: items.slice(start, end), next_cursor: end < items.length ? String(end) : null }
}

const isOpen = (status: InvestigationStatus | null) =>
  status !== 'approved' && status !== 'rejected'

function summary(): DashboardSummary {
  const open = alerts.filter((a) => isOpen(a.investigation_status))
  const count = <K extends string>(keys: K[], get: (k: K) => number) =>
    Object.fromEntries(keys.map((k) => [k, get(k)])) as Record<K, number>
  return {
    window_hours: 48,
    transactions_ingested: 286_400,
    alerts_open: open.length,
    alerts_by_reason: count(
      ['sanctioned_counterparty', 'scam_counterparty', 'ml_high_risk'],
      (r) => open.filter((a) => a.reasons.includes(r)).length,
    ),
    alerts_by_band: count(
      ['low', 'medium', 'high'],
      (b) => open.filter((a) => a.risk_band === b).length,
    ),
    investigations_by_status: count(
      ['queued', 'running', 'awaiting_review', 'approved', 'rejected', 'failed'],
      (s) => alerts.filter((a) => a.investigation_status === s).length,
    ),
    last_ingested_at: lastIngestedAt,
    ingestion_mode: 'live',
  }
}

function filterTransactions(f: TransactionFilters) {
  const address = f.address?.toLowerCase()
  return transactions.filter(
    (t) =>
      (!f.token || t.token === f.token) &&
      (!address || t.from_address === address || t.to_address === address) &&
      (f.flagged === undefined || (t.alert_id !== null) === f.flagged) &&
      (f.min_usd === undefined || (t.value_usd ?? 0) >= f.min_usd),
  )
}

function filterAlerts(f: AlertFilters) {
  return alerts.filter(
    (a) =>
      (!f.reason || a.reasons.includes(f.reason)) &&
      (!f.band || a.risk_band === f.band) &&
      (f.open === undefined || isOpen(a.investigation_status) === f.open),
  )
}

function notFound(): never {
  throw new ApiError(404, 'not_found', 'Not found')
}

const ADDRESS_RE = /^0x[0-9a-f]{40}$/

export const mockApi: Api = {
  dashboardSummary: () => delay(summary()),
  listAlerts: (args = {}) => delay(paginate(filterAlerts(args), args)),
  getAlert: async (id) => {
    const alert = alerts.find((a) => a.id === id) ?? notFound()
    const transaction = transactions.find((t) => t.id === alert.transaction_id) ?? notFound()
    const address_risk = alert.risk_band === null ? null : addressRisk(alert.address)
    return delay({ ...alert, transaction, address_risk })
  },
  listTransactions: (args = {}) => delay(paginate(filterTransactions(args), args)),
  getTransaction: async (id) => delay(transactions.find((t) => t.id === id) ?? notFound()),
  addressRisk: async (address) => {
    if (!ADDRESS_RE.test(address)) throw new ApiError(422, 'validation_error', 'Bad address')
    return delay(addressRisk(address), 800)
  },
}

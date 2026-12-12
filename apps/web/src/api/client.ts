import { clearSession, getSession } from '@/auth/session'
import { mockApi } from '@/mocks/handlers'
import { ApiError } from './errors'
import type {
  AddressRisk,
  Alert,
  AlertDetail,
  AlertFilters,
  ApiErrorBody,
  AuditEntry,
  ChatAnswer,
  DashboardSummary,
  DecisionChoice,
  DecisionResult,
  EventsPage,
  IntelligenceSummary,
  Investigation,
  InvestigationCreated,
  Page,
  Session,
  Transaction,
  TransactionFilters,
} from './types'

// Dev goes through the Vite proxy (vite.config.ts); production builds call the API directly.
const BASE_URL = import.meta.env.DEV
  ? ''
  : (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

// Mocks are on in dev and off in production builds unless VITE_USE_MOCKS says otherwise,
// so a deploy never serves fake data by accident.
const mockFlag = import.meta.env.VITE_USE_MOCKS
export const USE_MOCKS = mockFlag ? mockFlag === 'true' : import.meta.env.DEV

type Query = Record<string, string | number | boolean | undefined>

function toQueryString(query: Query): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

interface RequestOptions {
  method?: 'GET' | 'POST'
  query?: Query
  body?: unknown
}

function buildHeaders(hasBody: boolean): Record<string, string> {
  const headers: Record<string, string> = {}
  const token = getSession()?.access_token
  if (token) headers.Authorization = `Bearer ${token}`
  if (hasBody) headers['Content-Type'] = 'application/json'
  return headers
}

async function toApiError(res: Response, path: string): Promise<ApiError> {
  const err = (await res.json().catch(() => null)) as ApiErrorBody | null
  // An expired or invalid token: drop the session so the app shows the login page.
  if (res.status === 401 && path !== '/api/auth/login') clearSession()
  return new ApiError(
    res.status,
    err?.error?.code ?? 'internal_error',
    err?.error?.message ?? res.statusText,
  )
}

async function request<T>(path: string, { method = 'GET', query = {}, body }: RequestOptions = {}) {
  const hasBody = body !== undefined
  const res = await fetch(`${BASE_URL}${path}${toQueryString(query)}`, {
    method,
    headers: buildHeaders(hasBody),
    body: hasBody ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw await toApiError(res, path)
  return (await res.json()) as T
}

interface PageArgs {
  limit?: number
  cursor?: string | null
}

const page = (args: PageArgs) => ({ limit: args.limit, cursor: args.cursor ?? undefined })

const realApi = {
  login: (username: string, password: string) =>
    request<Session>('/api/auth/login', { method: 'POST', body: { username, password } }),
  dashboardSummary: () => request<DashboardSummary>('/api/dashboard/summary'),
  listAlerts: ({ limit, cursor, ...filters }: AlertFilters & PageArgs = {}) =>
    request<Page<Alert>>('/api/alerts', { query: { ...filters, ...page({ limit, cursor }) } }),
  getAlert: (id: string) => request<AlertDetail>(`/api/alerts/${id}`),
  listTransactions: ({ limit, cursor, ...filters }: TransactionFilters & PageArgs = {}) =>
    request<Page<Transaction>>('/api/transactions', {
      query: {
        ...filters,
        address: filters.address?.toLowerCase(),
        ...page({ limit, cursor }),
      },
    }),
  getTransaction: (id: string) => request<Transaction>(`/api/transactions/${id}`),
  addressRisk: (address: string) =>
    request<AddressRisk>(`/api/addresses/${address.toLowerCase()}/risk`),
  startInvestigation: (alertId: string) =>
    request<InvestigationCreated>('/api/investigations', {
      method: 'POST',
      body: { alert_id: alertId },
    }),
  getInvestigation: (id: string) => request<Investigation>(`/api/investigations/${id}`),
  listEvents: (id: string, after: number) =>
    request<EventsPage>(`/api/investigations/${id}/events`, { query: { after } }),
  chat: (id: string, message: string) =>
    request<ChatAnswer>(`/api/investigations/${id}/chat`, { method: 'POST', body: { message } }),
  decide: (id: string, decision: DecisionChoice, note: string | null) =>
    request<DecisionResult>(`/api/investigations/${id}/decision`, {
      method: 'POST',
      body: { decision, note },
    }),
  listAudit: (id: string, args: PageArgs = {}) =>
    request<Page<AuditEntry>>(`/api/investigations/${id}/audit`, { query: page(args) }),
  intelligenceSummary: () => request<IntelligenceSummary>('/api/intelligence/summary'),
}

export type Api = typeof realApi
export type { PageArgs }
export { ApiError }

export const api: Api = USE_MOCKS ? mockApi : realApi

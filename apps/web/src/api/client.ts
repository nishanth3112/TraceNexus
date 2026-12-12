import { mockApi } from '@/mocks/handlers'
import { ApiError } from './errors'
import type {
  AddressRisk,
  Alert,
  AlertDetail,
  AlertFilters,
  ApiErrorBody,
  DashboardSummary,
  Page,
  Transaction,
  TransactionFilters,
} from './types'

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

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

async function get<T>(path: string, query: Query = {}): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}${toQueryString(query)}`)
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiErrorBody | null
    throw new ApiError(
      res.status,
      body?.error?.code ?? 'internal_error',
      body?.error?.message ?? res.statusText,
    )
  }
  return (await res.json()) as T
}

interface PageArgs {
  limit?: number
  cursor?: string | null
}

const realApi = {
  dashboardSummary: () => get<DashboardSummary>('/api/dashboard/summary'),
  listAlerts: (filters: AlertFilters & PageArgs = {}) =>
    get<Page<Alert>>('/api/alerts', { ...filters, cursor: filters.cursor ?? undefined }),
  getAlert: (id: string) => get<AlertDetail>(`/api/alerts/${id}`),
  listTransactions: (filters: TransactionFilters & PageArgs = {}) =>
    get<Page<Transaction>>('/api/transactions', {
      ...filters,
      address: filters.address?.toLowerCase(),
      cursor: filters.cursor ?? undefined,
    }),
  getTransaction: (id: string) => get<Transaction>(`/api/transactions/${id}`),
  addressRisk: (address: string) =>
    get<AddressRisk>(`/api/addresses/${address.toLowerCase()}/risk`),
}

export type Api = typeof realApi
export type { PageArgs }
export { ApiError }

export const api: Api = USE_MOCKS ? mockApi : realApi

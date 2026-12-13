import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { api } from './client'
import type { AlertFilters, TransactionFilters } from './types'

export const useDashboardSummary = () =>
  useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: api.dashboardSummary,
    refetchInterval: 30_000,
  })

export const useAlerts = (filters: AlertFilters, limit = 50) =>
  useQuery({
    queryKey: ['alerts', filters, limit],
    queryFn: () => api.listAlerts({ ...filters, limit }),
    placeholderData: keepPreviousData,
    refetchInterval: 30_000,
  })

export const useTransactions = (filters: TransactionFilters) =>
  useInfiniteQuery({
    queryKey: ['transactions', filters],
    queryFn: ({ pageParam }) => api.listTransactions({ ...filters, cursor: pageParam }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  })

export const useLatestTransfers = () =>
  useQuery({
    queryKey: ['transactions', 'latest'],
    queryFn: () => api.listTransactions({ limit: 8 }),
    refetchInterval: 10_000,
  })

export const useIntelligenceSummary = () =>
  useQuery({
    queryKey: ['intelligence-summary'],
    queryFn: api.intelligenceSummary,
    refetchInterval: 60_000,
  })

export const useAddressRisk = (address: string | null) =>
  useQuery({
    queryKey: ['address-risk', address],
    queryFn: () => api.addressRisk(address!),
    enabled: address !== null,
    staleTime: 5 * 60_000,
  })

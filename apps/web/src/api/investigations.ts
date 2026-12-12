import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import type { DecisionChoice, EventsPage, InvestigationStatus } from './types'

// Investigation Workspace data (contract 4.4-4.8). Events poll every 2 s while the run is live.

const POLL_MS = 2000

export const isActive = (status: InvestigationStatus | null | undefined) =>
  status === 'queued' || status === 'running'

export const useAlert = (alertId: string) =>
  useQuery({ queryKey: ['alert', alertId], queryFn: () => api.getAlert(alertId) })

export const useInvestigation = (id: string | null) =>
  useQuery({
    queryKey: ['investigation', id],
    queryFn: () => api.getInvestigation(id!),
    enabled: id !== null,
  })

// Keeps every event seen so far and asks only for newer ones (`after=<last seq>`).
export function useEvents(id: string | null) {
  const qc = useQueryClient()
  return useQuery({
    queryKey: ['events', id],
    enabled: id !== null,
    queryFn: async (): Promise<EventsPage> => {
      const prev = qc.getQueryData<EventsPage>(['events', id])
      const after = prev?.items.at(-1)?.seq ?? 0
      const page = await api.listEvents(id!, after)
      const fresh = page.items.filter((e) => e.seq > after)
      return { items: [...(prev?.items ?? []), ...fresh], status: page.status }
    },
    refetchInterval: (query) => (isActive(query.state.data?.status) ? POLL_MS : false),
  })
}

export const useAudit = (id: string | null) =>
  useQuery({
    queryKey: ['audit', id],
    queryFn: () => api.listAudit(id!, { limit: 200 }),
    enabled: id !== null,
  })

function useRefreshCase() {
  const qc = useQueryClient()
  return (alertId: string, investigationId?: string) => {
    qc.invalidateQueries({ queryKey: ['alert', alertId] })
    qc.invalidateQueries({ queryKey: ['alerts'] })
    qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
    if (investigationId) {
      qc.invalidateQueries({ queryKey: ['investigation', investigationId] })
      qc.invalidateQueries({ queryKey: ['audit', investigationId] })
      qc.invalidateQueries({ queryKey: ['events', investigationId] })
    }
  }
}

export function useStartInvestigation(alertId: string) {
  const refresh = useRefreshCase()
  return useMutation({
    mutationFn: () => api.startInvestigation(alertId),
    onSuccess: (created) => refresh(alertId, created.id),
  })
}

export function useChat(alertId: string, id: string) {
  const refresh = useRefreshCase()
  return useMutation({
    mutationFn: (message: string) => api.chat(id, message),
    onSettled: () => refresh(alertId, id),
  })
}

export function useDecision(alertId: string, id: string) {
  const refresh = useRefreshCase()
  return useMutation({
    mutationFn: (args: { decision: DecisionChoice; note: string | null }) =>
      api.decide(id, args.decision, args.note),
    onSettled: () => refresh(alertId, id),
  })
}

import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useParams } from 'react-router'
import { useAlert, useEvents, useInvestigation } from '@/api/investigations'
import type { AlertDetail, Investigation } from '@/api/types'
import { ErrorState } from '@/components/common'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { RiskDetails } from '@/pages/transactions/AddressRiskPanel'
import { AgentTimeline } from './AgentTimeline'
import { AlertHeader } from './AlertHeader'
import { AuditLog } from './AuditLog'
import { ChatPanel } from './ChatPanel'
import { DecisionPanel } from './DecisionPanel'
import { ReportPanel } from './ReportPanel'
import { TransferPath } from './TransferPath'

function MlRiskCard({ alert }: { alert: AlertDetail }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>ML risk and list screening</CardTitle>
      </CardHeader>
      <CardContent>
        {alert.address_risk ? (
          <RiskDetails risk={alert.address_risk} />
        ) : (
          <p className="text-sm text-muted-foreground">Not scored by the ML model yet.</p>
        )}
      </CardContent>
    </Card>
  )
}

function FailedCard({ investigation }: { investigation: Investigation }) {
  return (
    <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm">
      <p className="font-medium text-destructive">Investigation failed</p>
      <p className="text-muted-foreground">
        {investigation.error?.message ?? 'Unknown error'} ({investigation.error?.code ?? 'error'})
      </p>
    </div>
  )
}

// Refetch the investigation (report, chat, decision) and audit whenever the polled status moves.
function useSyncOnStatus(invId: string | null, alertId: string, status: string | undefined) {
  const qc = useQueryClient()
  useEffect(() => {
    if (!invId || !status) return
    qc.invalidateQueries({ queryKey: ['investigation', invId] })
    qc.invalidateQueries({ queryKey: ['audit', invId] })
    qc.invalidateQueries({ queryKey: ['alert', alertId] })
  }, [qc, invId, alertId, status])
}

function CaseBody({ alert, invId }: { alert: AlertDetail; invId: string }) {
  const investigation = useInvestigation(invId)
  const events = useEvents(invId)
  useSyncOnStatus(invId, alert.id, events.data?.status)
  const inv = investigation.data

  if (investigation.error) return <ErrorState error={investigation.error} />
  if (!inv) return <Skeleton className="h-96 w-full" />
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[1fr_26rem]">
      <div className="flex flex-col gap-4">
        {inv.status === 'failed' && <FailedCard investigation={inv} />}
        <AgentTimeline
          events={events.data?.items ?? []}
          status={events.data?.status ?? inv.status}
        />
        {inv.report && <ReportPanel report={inv.report} mlBand={alert.risk_band} />}
      </div>
      <div className="flex flex-col gap-4">
        <DecisionPanel investigation={inv} />
        <ChatPanel investigation={inv} />
        <MlRiskCard alert={alert} />
        <AuditLog investigationId={inv.id} />
      </div>
    </div>
  )
}

export function InvestigationWorkspace() {
  const { alertId = '' } = useParams()
  const { data: alert, error, isPending } = useAlert(alertId)

  if (error) return <ErrorState error={error} />
  if (isPending) return <Skeleton className="h-96 w-full" />
  return (
    <div className="flex flex-col gap-6">
      <AlertHeader alert={alert} />
      <TransferPath alert={alert} />
      {alert.investigation_id ? (
        <CaseBody key={alert.investigation_id} alert={alert} invId={alert.investigation_id} />
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-[1fr_26rem]">
          <div className="rounded-lg border border-dashed p-10 text-center text-sm text-muted-foreground">
            No investigation yet. An analyst can start one: four agents triage the alert, analyse
            the address, retrieve policy, and draft a cited recommendation for review.
          </div>
          <MlRiskCard alert={alert} />
        </div>
      )}
    </div>
  )
}

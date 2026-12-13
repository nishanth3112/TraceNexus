import { Play } from 'lucide-react'
import { useStartInvestigation } from '@/api/investigations'
import type { AlertDetail, InvestigationStatus } from '@/api/types'
import { useSession } from '@/auth/session'
import { ReasonBadges, RiskBadge, StatusBadge } from '@/components/badges'
import { HexLink } from '@/components/common'
import { Button } from '@/components/ui/button'
import { formatTime, formatTokenAmount, formatUsd } from '@/lib/format'

function StartButton({ alertId, status }: { alertId: string; status: InvestigationStatus | null }) {
  const session = useSession()
  const start = useStartInvestigation(alertId)
  // A new run is allowed when there is none yet, or the last one failed (contract 4.4).
  if (session?.role !== 'analyst' || (status && status !== 'failed')) return null
  return (
    <div className="flex flex-col items-end gap-1">
      <Button className="min-h-11 px-4" onClick={() => start.mutate()} disabled={start.isPending}>
        <Play /> {status === 'failed' ? 'Re-run investigation' : 'Start investigation'}
      </Button>
      {start.error && <span className="text-xs text-destructive">{start.error.message}</span>}
    </div>
  )
}

export function AlertHeader({ alert }: { alert: AlertDetail }) {
  const tx = alert.transaction
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="flex flex-col gap-2">
        <h1 className="flex flex-wrap items-center gap-2 font-display text-[30px] leading-tight font-semibold tracking-[-0.02em]">
          Investigation <HexLink value={alert.address} kind="address" />
        </h1>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <ReasonBadges reasons={alert.reasons} />
          <RiskBadge band={alert.risk_band} score={alert.risk_score} />
          <StatusBadge status={alert.investigation_status} />
        </div>
        <p className="text-sm text-muted-foreground">
          {formatTokenAmount(tx.value, tx.decimals)} {tx.token} ({formatUsd(tx.value_usd)}) ·{' '}
          <HexLink value={tx.tx_hash} kind="tx" /> · alert raised {formatTime(alert.created_at)}
        </p>
      </div>
      <StartButton alertId={alert.id} status={alert.investigation_status} />
    </div>
  )
}

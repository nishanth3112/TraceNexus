import { ArrowRight } from 'lucide-react'
import type { AlertDetail } from '@/api/types'
import { ReasonBadges, RiskBadge } from '@/components/badges'
import { HexLink } from '@/components/common'
import { GrowBar } from '@/components/motion'
import { formatTokenAmount, formatUsd } from '@/lib/format'
import { cn } from '@/lib/utils'

// The flagged node carries the alert's own badges (list-hit reasons and the model score).
function Node({ address, alert }: { address: string; alert: AlertDetail }) {
  const flagged = address.toLowerCase() === alert.address.toLowerCase()
  return (
    <div
      className={cn(
        'flex flex-col gap-1 rounded-md border px-3 py-2',
        flagged ? 'border-signal/60' : 'border-border-strong',
      )}
    >
      <span className="text-xs text-muted-foreground">
        {flagged ? 'Flagged address' : 'Address'}
      </span>
      <HexLink value={address} kind="address" />
      {flagged && (
        <div className="flex flex-wrap items-center gap-1">
          <ReasonBadges reasons={alert.reasons} />
          <RiskBadge band={alert.risk_band} score={alert.risk_score} />
        </div>
      )}
    </div>
  )
}

// Only the alert's own transfer: sender → receiver, nothing inferred beyond it.
export function TransferPath({ alert }: { alert: AlertDetail }) {
  const tx = alert.transaction
  if (!tx) return null
  return (
    <section aria-label="Transfer path">
      <div className="flex flex-wrap items-center gap-3">
        <Node address={tx.from_address} alert={alert} />
        <div className="flex min-w-40 flex-1 flex-col items-center gap-1">
          <span className="font-mono text-sm text-signal">
            {formatTokenAmount(tx.value, tx.decimals)} {tx.token}
          </span>
          <div className="flex w-full items-center gap-1 text-ice">
            <div className="h-px flex-1 overflow-hidden bg-border">
              <GrowBar fraction={1} className="bg-ice" />
            </div>
            <ArrowRight className="size-4" aria-hidden />
          </div>
          <span className="font-mono text-xs text-muted-foreground">{formatUsd(tx.value_usd)}</span>
        </div>
        <Node address={tx.to_address} alert={alert} />
      </div>
    </section>
  )
}

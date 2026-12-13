import { ArrowRight } from 'lucide-react'
import type { AlertDetail } from '@/api/types'
import { ReasonBadges, RiskBadge } from '@/components/badges'
import { HexLink } from '@/components/common'
import { GrowBar } from '@/components/motion'
import { formatTokenAmount, formatUsd } from '@/lib/format'
import { cn } from '@/lib/utils'

function Node({ address, flagged }: { address: string; flagged: boolean }) {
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
    </div>
  )
}

// Only the alert's own transfer: sender → receiver, nothing inferred beyond it. The flagged
// address carries its badges (list-hit reasons and the model score) from the alert itself.
export function TransferPath({ alert }: { alert: AlertDetail }) {
  const tx = alert.transaction
  if (!tx) return null
  const flagged = alert.address.toLowerCase()
  return (
    <section aria-label="Transfer path" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-3">
        <Node address={tx.from_address} flagged={tx.from_address.toLowerCase() === flagged} />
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
        <Node address={tx.to_address} flagged={tx.to_address.toLowerCase() === flagged} />
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        Flagged address:
        <ReasonBadges reasons={alert.reasons} />
        <RiskBadge band={alert.risk_band} score={alert.risk_score} />
      </div>
    </section>
  )
}

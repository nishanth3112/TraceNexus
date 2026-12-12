import type { AlertReason, InvestigationStatus, RiskBand } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { humanize, REASON_LABELS } from '@/lib/format'
import { cn } from '@/lib/utils'

const BAND_STYLES: Record<RiskBand, string> = {
  high: 'bg-red-500/15 text-red-700 dark:text-red-400',
  medium: 'bg-amber-500/15 text-amber-700 dark:text-amber-400',
  low: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400',
}

interface RiskBadgeProps {
  band: RiskBand | null
  score?: number | null
}

export function RiskBadge({ band, score }: RiskBadgeProps) {
  if (band === null) {
    return (
      <Badge variant="outline" className="text-muted-foreground" title="No ML score yet">
        Unscored
      </Badge>
    )
  }
  return (
    <Badge className={cn('capitalize', BAND_STYLES[band])}>
      {band}
      {typeof score === 'number' && (
        <span className="tabular-nums opacity-70">{score.toFixed(2)}</span>
      )}
    </Badge>
  )
}

export function ReasonBadges({ reasons }: { reasons: AlertReason[] }) {
  return (
    <div className="flex flex-wrap gap-1">
      {reasons.map((reason) => (
        <Badge
          key={reason}
          variant={reason === 'sanctioned_counterparty' ? 'destructive' : 'secondary'}
        >
          {REASON_LABELS[reason]}
        </Badge>
      ))}
    </div>
  )
}

export function StatusBadge({ status }: { status: InvestigationStatus | null }) {
  if (!status) return <span className="text-xs text-muted-foreground">Not started</span>
  const variant = status === 'awaiting_review' ? 'default' : 'outline'
  return <Badge variant={variant}>{humanize(status)}</Badge>
}

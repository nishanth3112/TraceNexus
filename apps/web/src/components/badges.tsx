import { Loader2 } from 'lucide-react'
import type { AlertReason, InvestigationStatus, Recommendation, RiskBand } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { humanize, RECOMMENDATION_LABELS, REASON_LABELS } from '@/lib/format'
import { cn } from '@/lib/utils'

// Colour roles (docs/design.md): signal = high risk and list hits, amber = medium risk and
// awaiting review, ice = agents working and approved, muted = everything settled or low.
const SIGNAL = 'bg-signal text-signal-foreground'
const AMBER_OUTLINE = 'border-amber/60 bg-transparent text-amber'
const AMBER_TINT = 'bg-amber/12 text-amber'
const ICE_TINT = 'bg-ice/12 text-ice'
const MUTED = 'bg-muted text-muted-foreground'
const MUTED_OUTLINE = 'border-border-strong bg-transparent text-muted-foreground'

const BAND_STYLES: Record<RiskBand, string> = {
  high: SIGNAL,
  medium: AMBER_OUTLINE,
  low: MUTED,
}

interface RiskBadgeProps {
  band: RiskBand | null
  score?: number | null
}

export function RiskBadge({ band, score }: RiskBadgeProps) {
  if (band === null) {
    return (
      <Badge variant="outline" className={MUTED_OUTLINE} title="No ML score yet">
        Unscored
      </Badge>
    )
  }
  return (
    <Badge className={cn('capitalize', BAND_STYLES[band])}>
      {band}
      {typeof score === 'number' && (
        <span className="font-mono tabular-nums opacity-80">{score.toFixed(2)}</span>
      )}
    </Badge>
  )
}

// Sanctioned and scam reasons are list hits, so they take the signal colour.
export function ReasonBadges({ reasons }: { reasons: AlertReason[] }) {
  return (
    <div className="flex flex-wrap gap-1">
      {reasons.map((reason) => (
        <Badge key={reason} className={reason === 'ml_high_risk' ? MUTED : SIGNAL}>
          {REASON_LABELS[reason]}
        </Badge>
      ))}
    </div>
  )
}

const STATUS_STYLES: Record<InvestigationStatus, string> = {
  queued: MUTED_OUTLINE,
  running: ICE_TINT,
  awaiting_review: AMBER_TINT,
  approved: 'bg-ice text-background',
  rejected: MUTED,
  failed: MUTED,
}

export function StatusBadge({ status }: { status: InvestigationStatus | null }) {
  if (!status) return <span className="text-xs text-muted-foreground">Not started</span>
  return (
    <Badge variant="outline" className={STATUS_STYLES[status]}>
      {status === 'running' && <Loader2 className="animate-spin motion-reduce:animate-none" />}
      {humanize(status)}
    </Badge>
  )
}

const RECOMMENDATION_STYLES: Record<Recommendation, string> = {
  escalate: SIGNAL,
  monitor: AMBER_OUTLINE,
  close: MUTED,
  insufficient_evidence: MUTED_OUTLINE,
}

export function RecommendationBadge({ value }: { value: Recommendation }) {
  return (
    <Badge
      variant="outline"
      className={cn('h-7 px-3 text-sm font-semibold', RECOMMENDATION_STYLES[value])}
    >
      {RECOMMENDATION_LABELS[value]}
    </Badge>
  )
}

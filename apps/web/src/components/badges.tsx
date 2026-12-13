import { Loader2 } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import type { AlertReason, InvestigationStatus, Recommendation, RiskBand } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { humanize, RECOMMENDATION_LABELS, REASON_LABELS } from '@/lib/format'
import { spring, usePrefersReducedMotion } from '@/lib/motion'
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

// When the status changes (say, after a decision) the new chip pops in; the first render doesn't.
export function StatusBadge({ status }: { status: InvestigationStatus | null }) {
  const reduce = usePrefersReducedMotion()
  if (!status) return <span className="text-xs text-muted-foreground">Not started</span>
  return (
    <AnimatePresence initial={false} mode="wait">
      <motion.span
        key={status}
        className="inline-flex"
        initial={reduce ? false : { opacity: 0, scale: 0.85 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={spring.snap}
      >
        <Badge variant="outline" className={STATUS_STYLES[status]}>
          {status === 'running' && <Loader2 className="animate-spin motion-reduce:animate-none" />}
          {humanize(status)}
        </Badge>
      </motion.span>
    </AnimatePresence>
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
      className={cn('h-8 px-3.5 text-base font-semibold', RECOMMENDATION_STYLES[value])}
    >
      {RECOMMENDATION_LABELS[value]}
    </Badge>
  )
}

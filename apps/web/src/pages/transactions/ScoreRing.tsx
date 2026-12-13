import { motion } from 'motion/react'
import type { RiskBand } from '@/api/types'
import { spring, usePrefersReducedMotion } from '@/lib/motion'

const STROKE: Record<RiskBand, string> = {
  high: 'stroke-signal',
  medium: 'stroke-amber',
  low: 'stroke-muted-foreground',
}

// The model score (0..1) as a ring. Motion draws pathLength through stroke-dashoffset; under
// reduced motion the ring renders at its value, since MotionConfig only stops transforms.
export function ScoreRing({ score, band }: { score: number; band: RiskBand }) {
  const reduce = usePrefersReducedMotion()
  return (
    <div
      className="relative size-16 shrink-0"
      role="img"
      aria-label={`Model score ${score.toFixed(2)}`}
    >
      <svg viewBox="0 0 64 64" className="size-16 -rotate-90">
        <circle cx="32" cy="32" r="28" fill="none" strokeWidth="6" className="stroke-muted" />
        <motion.circle
          cx="32"
          cy="32"
          r="28"
          fill="none"
          strokeWidth="6"
          strokeLinecap="round"
          className={STROKE[band]}
          initial={reduce ? false : { pathLength: 0 }}
          animate={{ pathLength: score }}
          transition={spring.panel}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center font-mono text-sm tabular-nums">
        {score.toFixed(2)}
      </span>
    </div>
  )
}

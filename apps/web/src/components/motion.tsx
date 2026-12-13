import { animate, motion, useMotionValue, useTransform } from 'motion/react'
import { useEffect } from 'react'
import { countUp, spring, usePrefersReducedMotion } from '@/lib/motion'
import { cn } from '@/lib/utils'

interface CountUpProps {
  value: number
  format: (value: number) => string
}

// Counts from 0 on mount, then from the old value to the new one when a polled value changes.
// With reduced motion it shows the number straight away.
export function CountUp({ value, format }: CountUpProps) {
  const reduce = usePrefersReducedMotion()
  const current = useMotionValue(reduce ? value : 0)
  const text = useTransform(current, format)
  useEffect(() => {
    if (reduce) {
      current.set(value)
      return
    }
    const controls = animate(current, value, countUp)
    return () => controls.stop()
  }, [current, value, reduce])
  return <motion.span>{text}</motion.span>
}

interface GrowBarProps {
  fraction: number // 0..1 of the track
  className?: string
}

// A small inline meter for table cells; the number beside it stays the source of truth.
export function MiniBar({ fraction, className = 'bg-ice' }: GrowBarProps) {
  return (
    <div aria-hidden className="mt-1 ml-auto h-1 w-16 overflow-hidden rounded-full bg-muted">
      <GrowBar fraction={fraction} className={className} />
    </div>
  )
}

// A bar that grows from the left. MotionConfig's reducedMotion="user" makes it jump instead.
export function GrowBar({ fraction, className }: GrowBarProps) {
  return (
    <motion.div
      className={cn('h-full origin-left', className)}
      initial={{ scaleX: 0 }}
      animate={{ scaleX: Math.min(1, Math.max(0, fraction)) }}
      transition={spring.panel}
    />
  )
}

import type { Transition } from 'motion/react'

// Motion tokens (docs/design.md). Use only these, and animate only transform and opacity.
export const spring = {
  // sections, drawers, progress bars, chart bars
  panel: { type: 'spring', stiffness: 260, damping: 30 },
  // buttons, chips, toggles, chat bubbles
  snap: { type: 'spring', stiffness: 420, damping: 32 },
} satisfies Record<string, Transition>

export const press = {
  whileHover: { y: -1 },
  whileTap: { scale: 0.97 },
  transition: spring.snap,
}

export const countUp = { duration: 0.9, ease: 'easeOut' } satisfies Transition

const STAGGER_S = 0.04
const MAX_STAGGERED = 8

// Props for an entering element; item 8 and later enter together with item 7. With reduced
// motion the element just renders in place: MotionConfig stops slides but would still fade.
export function enter(reduce: boolean | null, index = 0) {
  if (reduce) return { initial: false } as const
  return {
    initial: { opacity: 0, y: 10 },
    animate: { opacity: 1, y: 0 },
    transition: { ...spring.panel, delay: Math.min(index, MAX_STAGGERED - 1) * STAGGER_S },
  }
}

import { usePrefersReducedMotion } from '@/lib/motion'

// Marks one evidence card (ReportPanel styles [data-highlighted]) and scrolls to it only if it's
// off-screen. Chips live in the report and in chat, so the card is found by its element id.
function highlight(id: string, reduce: boolean) {
  const card = document.getElementById(`evidence-${id}`)
  if (!card) return
  document
    .querySelectorAll('[data-highlighted]')
    .forEach((el) => el.removeAttribute('data-highlighted'))
  card.setAttribute('data-highlighted', '')
  const { top, bottom } = card.getBoundingClientRect()
  if (top < 0 || bottom > window.innerHeight) {
    card.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' })
  }
}

// A claim's or chat answer's evidence ID. An ID the report doesn't contain is struck through.
export function EvidenceChip({ id, known }: { id: string; known: boolean }) {
  const reduce = usePrefersReducedMotion()
  if (!known) {
    return (
      <span className="rounded bg-muted px-1 font-mono text-xs text-muted-foreground line-through">
        {id}
      </span>
    )
  }
  return (
    <button
      type="button"
      aria-label={`Show evidence ${id}`}
      onClick={() => highlight(id, reduce)}
      className="rounded bg-ice/12 px-1 font-mono text-xs text-ice outline-none hover:bg-ice/20 focus-visible:ring-2 focus-visible:ring-ring"
    >
      {id}
    </button>
  )
}

export function EvidenceChips({ ids, known }: { ids: string[]; known: Set<string> }) {
  return (
    <span className="ml-1 inline-flex flex-wrap gap-1 align-middle">
      {ids.map((id) => (
        <EvidenceChip key={id} id={id} known={known.has(id)} />
      ))}
    </span>
  )
}

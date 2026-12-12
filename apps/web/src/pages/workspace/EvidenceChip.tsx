// A claim's or chat answer's evidence ID. Clicking it scrolls to the evidence item in the report.
export function EvidenceChip({ id, known }: { id: string; known: boolean }) {
  if (!known) {
    return (
      <span className="rounded bg-muted px-1 font-mono text-[11px] text-muted-foreground line-through">
        {id}
      </span>
    )
  }
  return (
    <a
      href={`#evidence-${id}`}
      onClick={(e) => {
        e.preventDefault()
        const el = document.getElementById(`evidence-${id}`)
        el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
        el?.animate([{ backgroundColor: 'var(--muted)' }, { backgroundColor: 'transparent' }], 1200)
      }}
      className="rounded bg-primary/10 px-1 font-mono text-[11px] text-primary hover:bg-primary/20"
    >
      {id}
    </a>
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

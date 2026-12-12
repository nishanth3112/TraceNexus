import { useDashboardSummary } from '@/api/queries'
import type { AlertReason, DashboardSummary } from '@/api/types'
import { ErrorState, PageHeader, StatCard } from '@/components/common'
import { Skeleton } from '@/components/ui/skeleton'
import { formatCount, humanize, REASON_LABELS, timeAgo } from '@/lib/format'
import { AlertQueue } from './AlertQueue'
import { BreakdownCard } from './BreakdownCard'

const BAND_BARS = {
  high: 'h-full bg-red-500',
  medium: 'h-full bg-amber-500',
  low: 'h-full bg-emerald-500',
}

function Stats({ s }: { s: DashboardSummary }) {
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <StatCard
        label={`Transfers ingested (${s.window_hours}h)`}
        value={formatCount(s.transactions_ingested)}
      />
      <StatCard label="Open alerts" value={formatCount(s.alerts_open)} />
      <StatCard
        label="Awaiting review"
        value={formatCount(s.investigations_by_status.awaiting_review)}
        hint={`${s.investigations_by_status.running + s.investigations_by_status.queued} in progress`}
      />
      <StatCard
        label="Ingestion"
        value={<span className="capitalize">{s.ingestion_mode}</span>}
        hint={`Last transfer ${timeAgo(s.last_ingested_at)}`}
      />
    </div>
  )
}

function Breakdowns({ s }: { s: DashboardSummary }) {
  const reasons = Object.entries(s.alerts_by_reason).map(([k, v]) => ({
    label: REASON_LABELS[k as AlertReason],
    value: v,
  }))
  const bands = (['high', 'medium', 'low'] as const).map((b) => ({
    label: humanize(b),
    value: s.alerts_by_band[b],
    barClass: BAND_BARS[b],
  }))
  // alerts_by_band counts scored alerts only, so the rest of the open alerts are unscored.
  const unscored = s.alerts_open - bands.reduce((sum, b) => sum + b.value, 0)
  if (unscored > 0)
    bands.push({ label: 'Unscored', value: unscored, barClass: 'h-full bg-muted-foreground/40' })
  const statuses = Object.entries(s.investigations_by_status).map(([k, v]) => ({
    label: humanize(k),
    value: v,
  }))
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <BreakdownCard title="Open alerts by reason" rows={reasons} />
      <BreakdownCard title="Open alerts by risk band" rows={bands} />
      <BreakdownCard title="Investigations by status" rows={statuses} />
    </div>
  )
}

export function CommandCenter() {
  const { data, error, isPending } = useDashboardSummary()
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Command Center"
        description="Ethereum transfers screened against OFAC and scam lists, scored by ML."
      />
      {error && <ErrorState error={error} />}
      {isPending && <Skeleton className="h-28 w-full" />}
      {data && (
        <>
          <Stats s={data} />
          <Breakdowns s={data} />
        </>
      )}
      <AlertQueue />
    </div>
  )
}

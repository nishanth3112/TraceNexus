import { useDashboardSummary } from '@/api/queries'
import type { AlertReason, DashboardSummary, IngestionMode, InvestigationStatus } from '@/api/types'
import { ErrorState, PageHeader, StatCard } from '@/components/common'
import { CountUp } from '@/components/motion'
import { Skeleton } from '@/components/ui/skeleton'
import { formatCount, humanize, REASON_LABELS, timeAgo } from '@/lib/format'
import { AlertQueue } from './AlertQueue'
import { BreakdownCard } from './BreakdownCard'
import { LatestTransfers } from './LatestTransfers'

// Colour roles (docs/design.md): list hits and high risk in signal, review in amber, agent work in ice.
const BAND_BARS = { high: 'bg-signal', medium: 'bg-amber', low: 'bg-muted-foreground' }
const REASON_BARS: Record<AlertReason, string> = {
  sanctioned_counterparty: 'bg-signal',
  scam_counterparty: 'bg-signal',
  ml_high_risk: 'bg-muted-foreground',
}
const STATUS_BARS: Record<InvestigationStatus, string> = {
  queued: 'bg-muted-foreground',
  running: 'bg-ice',
  awaiting_review: 'bg-amber',
  approved: 'bg-ice',
  rejected: 'bg-muted-foreground',
  failed: 'bg-muted-foreground',
}

const count = (n: number) => formatCount(Math.round(n))

// A status indicator, so it may loop; it stops under reduced motion.
function LiveDot({ mode }: { mode: IngestionMode }) {
  const color = mode === 'live' ? 'bg-ice' : 'bg-amber'
  return (
    <span aria-hidden className="relative mr-2 inline-flex size-2.5 align-middle">
      <span
        className={`absolute inset-0 animate-ping rounded-full opacity-60 motion-reduce:animate-none ${color}`}
      />
      <span className={`relative size-2.5 rounded-full ${color}`} />
    </span>
  )
}

function Stats({ s }: { s: DashboardSummary }) {
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <StatCard
        label={`Transfers ingested (${s.window_hours}h)`}
        value={<CountUp value={s.transactions_ingested} format={count} />}
      />
      <StatCard label="Open alerts" value={<CountUp value={s.alerts_open} format={count} />} />
      <StatCard
        label="Awaiting review"
        value={<CountUp value={s.investigations_by_status.awaiting_review} format={count} />}
        hint={`${s.investigations_by_status.running + s.investigations_by_status.queued} in progress`}
      />
      <StatCard
        label="Ingestion"
        value={
          <span className="capitalize">
            <LiveDot mode={s.ingestion_mode} />
            {s.ingestion_mode}
          </span>
        }
        hint={`Last transfer ${timeAgo(s.last_ingested_at)}`}
      />
    </div>
  )
}

function Breakdowns({ s }: { s: DashboardSummary }) {
  const reasons = Object.entries(s.alerts_by_reason).map(([k, v]) => ({
    label: REASON_LABELS[k as AlertReason],
    value: v,
    barClass: REASON_BARS[k as AlertReason],
  }))
  const bands = (['high', 'medium', 'low'] as const).map((b) => ({
    label: humanize(b),
    value: s.alerts_by_band[b],
    barClass: BAND_BARS[b],
  }))
  // alerts_by_band counts scored alerts only, so the rest of the open alerts are unscored.
  const unscored = s.alerts_open - bands.reduce((sum, b) => sum + b.value, 0)
  if (unscored > 0)
    bands.push({ label: 'Unscored', value: unscored, barClass: 'bg-muted-foreground/40' })
  const statuses = Object.entries(s.investigations_by_status).map(([k, v]) => ({
    label: humanize(k),
    value: v,
    barClass: STATUS_BARS[k as InvestigationStatus],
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
      <LatestTransfers />
      <AlertQueue />
    </div>
  )
}

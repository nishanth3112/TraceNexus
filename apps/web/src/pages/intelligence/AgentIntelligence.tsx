import { useIntelligenceSummary } from '@/api/queries'
import type { IntelligenceSummary, ModelUsage } from '@/api/types'
import { ErrorState, PageHeader, StatCard } from '@/components/common'
import { CountUp, MiniBar } from '@/components/motion'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatCost, formatCount, formatLatency, formatPercent } from '@/lib/format'
import { BreakdownCard } from '@/pages/command-center/BreakdownCard'
import { EvalResults } from './EvalResults'

const count = (n: number) => formatCount(Math.round(n))

function Stats({ s }: { s: IntelligenceSummary }) {
  const errors = s.models.reduce((total, m) => total + m.errors, 0)
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <StatCard label="Model calls" value={<CountUp value={s.total_calls} format={count} />} />
      <StatCard
        label="Total cost"
        value={<CountUp value={s.total_cost_usd} format={formatCost} />}
      />
      <StatCard
        label="Fallback rate"
        value={<CountUp value={s.fallback_rate} format={formatPercent} />}
        hint="Calls served by a fallback model"
      />
      <StatCard
        label="Failed calls"
        value={<CountUp value={errors} format={count} />}
        hint="Retried or fell back"
      />
    </div>
  )
}

// totalCalls: every model's calls, so the bar is this model's share of the traffic.
function ModelRow({ m, totalCalls }: { m: ModelUsage; totalCalls: number }) {
  return (
    <TableRow>
      <TableCell>
        <div className="font-medium">{m.model}</div>
        <div className="text-xs text-muted-foreground">{m.provider}</div>
      </TableCell>
      <TableCell className="text-right font-mono tabular-nums">
        {formatCount(m.calls)}
        <MiniBar fraction={totalCalls ? m.calls / totalCalls : 0} />
      </TableCell>
      <TableCell className="text-right font-mono tabular-nums">
        {formatCount(m.input_tokens)} / {formatCount(m.output_tokens)}
      </TableCell>
      <TableCell className="text-right font-mono tabular-nums">{formatCost(m.cost_usd)}</TableCell>
      <TableCell className="text-right font-mono tabular-nums">
        {formatLatency(m.avg_latency_ms)}
      </TableCell>
      <TableCell className="text-right font-mono tabular-nums">{formatCount(m.errors)}</TableCell>
    </TableRow>
  )
}

function ModelTable({ models }: { models: ModelUsage[] }) {
  const totalCalls = models.reduce((total, m) => total + m.calls, 0)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Models</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Model</TableHead>
              <TableHead className="text-right">Calls</TableHead>
              <TableHead className="text-right">Tokens in / out</TableHead>
              <TableHead className="text-right">Cost</TableHead>
              <TableHead className="text-right">Avg latency</TableHead>
              <TableHead className="text-right">Errors</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {models.map((m) => (
              <ModelRow key={m.model} m={m} totalCalls={totalCalls} />
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}

function Body({ s }: { s: IntelligenceSummary }) {
  const reasons = s.routing_reasons.map((r) => ({
    label: r.reason,
    value: r.calls,
    barClass: 'bg-ice',
  }))
  return (
    <>
      <Stats s={s} />
      <ModelTable models={s.models} />
      <div className="grid gap-4 xl:grid-cols-2">
        <BreakdownCard title="Why each model was picked" rows={reasons} wide />
        <EvalResults run={s.latest_eval} />
      </div>
    </>
  )
}

export function AgentIntelligence() {
  const { data, error, isPending } = useIntelligenceSummary()
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Agent Intelligence"
        description="How the gateway routes each agent task across Gemini, Qwen and Llama, what it costs, and how the setups score on the frozen evals."
      />
      {error && <ErrorState error={error} />}
      {isPending && <Skeleton className="h-96 w-full" />}
      {data && <Body s={data} />}
    </div>
  )
}

import { USE_MOCKS } from '@/api/client'
import type { IntelligenceSummary } from '@/api/types'
import { MiniBar } from '@/components/motion'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  formatCost,
  formatLatency,
  formatPercent,
  formatTime,
  humanize,
  SETUP_LABELS,
} from '@/lib/format'

type LatestEval = NonNullable<IntelligenceSummary['latest_eval']>

function EvalTable({ run }: { run: LatestEval }) {
  const best = Math.max(...run.setups.map((s) => s.accuracy))
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Setup</TableHead>
          <TableHead className="text-right">Accuracy</TableHead>
          <TableHead className="text-right">Citations resolve</TableHead>
          <TableHead className="text-right">Avg cost</TableHead>
          <TableHead className="text-right">Avg latency</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {run.setups.map((s) => (
          <TableRow key={s.setup}>
            <TableCell className="font-medium">
              {SETUP_LABELS[s.setup] ?? humanize(s.setup)}
            </TableCell>
            <TableCell
              className={`text-right font-mono tabular-nums ${s.accuracy === best ? 'font-semibold' : ''}`}
            >
              {formatPercent(s.accuracy)}
              <MiniBar fraction={s.accuracy} />
            </TableCell>
            <TableCell className="text-right font-mono tabular-nums">
              {formatPercent(s.citation_rate)}
              {s.citation_rate !== null && <MiniBar fraction={s.citation_rate} />}
            </TableCell>
            <TableCell className="text-right font-mono tabular-nums">
              {formatCost(s.avg_cost_usd)}
            </TableCell>
            <TableCell className="text-right font-mono tabular-nums">
              {formatLatency(s.avg_latency_ms)}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

export function EvalResults({ run }: { run: IntelligenceSummary['latest_eval'] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evaluation</CardTitle>
        <CardDescription>
          {run
            ? `${run.scenario_count} frozen scenarios, run ${formatTime(run.run_at)}. Accuracy is the share with the expected recommendation; citations resolve when every evidence ID in a claim exists.`
            : 'Frozen scenarios compared across setups.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {run ? (
          <EvalTable run={run} />
        ) : (
          <p className="text-sm text-muted-foreground">
            No eval run saved yet. Run <code>uv run python -m trace_nexus.evals.run</code>.
          </p>
        )}
        {run && USE_MOCKS && (
          <p className="text-xs text-muted-foreground">
            Mock data: the agent rows are placeholders until the live eval run.
          </p>
        )}
      </CardContent>
    </Card>
  )
}

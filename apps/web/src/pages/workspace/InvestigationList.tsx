import { Link } from 'react-router'
import { useAlerts } from '@/api/queries'
import type { InvestigationStatus } from '@/api/types'
import { ReasonBadges, RiskBadge, StatusBadge } from '@/components/badges'
import { ErrorState, HexLink, PageHeader } from '@/components/common'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatUsd, timeAgo } from '@/lib/format'

// Review queue first, then live runs, then closed cases.
const ORDER: InvestigationStatus[] = [
  'awaiting_review',
  'running',
  'queued',
  'failed',
  'approved',
  'rejected',
]

// The contract has no investigations list, so this reads the alerts that have one.
// Limit: only the newest 200 alerts, so older investigated alerts drop off the list.
export function InvestigationList() {
  const { data, error, isPending } = useAlerts({}, 200)
  const rows = (data?.items ?? [])
    .filter((a) => a.investigation_status !== null)
    .sort((a, b) => ORDER.indexOf(a.investigation_status!) - ORDER.indexOf(b.investigation_status!))

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Investigation Workspace"
        description="Alerts with an investigation, review queue first. Start new ones from the Command Center."
      />
      {error && <ErrorState error={error} />}
      {isPending && <Skeleton className="h-64 w-full" />}
      {data && (
        <Card>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Status</TableHead>
                  <TableHead>Alert</TableHead>
                  <TableHead>Address</TableHead>
                  <TableHead>Reasons</TableHead>
                  <TableHead>Risk</TableHead>
                  <TableHead className="text-right">Value</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell>
                      <StatusBadge status={a.investigation_status} />
                    </TableCell>
                    <TableCell>
                      <Link to={`/alerts/${a.id}`} className="hover:underline">
                        Open · {timeAgo(a.created_at)}
                      </Link>
                    </TableCell>
                    <TableCell>
                      <HexLink value={a.address} kind="address" />
                    </TableCell>
                    <TableCell>
                      <ReasonBadges reasons={a.reasons} />
                    </TableCell>
                    <TableCell>
                      <RiskBadge band={a.risk_band} score={a.risk_score} />
                    </TableCell>
                    <TableCell className="text-right font-mono tabular-nums">
                      {formatUsd(a.value_usd)}
                    </TableCell>
                  </TableRow>
                ))}
                {rows.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                      No investigations yet.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  )
}

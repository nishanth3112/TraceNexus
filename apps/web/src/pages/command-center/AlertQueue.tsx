import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useAlerts } from '@/api/queries'
import type { RiskBand } from '@/api/types'
import { ReasonBadges, RiskBadge, StatusBadge } from '@/components/badges'
import { ErrorState, HexLink } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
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

const BANDS: (RiskBand | undefined)[] = [undefined, 'high', 'medium', 'low']

function BandFilter({
  value,
  onChange,
}: {
  value: RiskBand | undefined
  onChange: (b: RiskBand | undefined) => void
}) {
  return (
    <div className="flex gap-1">
      {BANDS.map((band) => (
        <Button
          key={band ?? 'all'}
          size="xs"
          variant={value === band ? 'default' : 'outline'}
          onClick={() => onChange(band)}
          className="capitalize"
        >
          {band ?? 'All'}
        </Button>
      ))}
    </div>
  )
}

export function AlertQueue() {
  const [band, setBand] = useState<RiskBand | undefined>()
  const navigate = useNavigate()
  const { data, error, isPending } = useAlerts({ open: true, band }, 15)

  return (
    <Card>
      <CardHeader>
        <CardTitle>Open alerts</CardTitle>
        <CardAction>
          <BandFilter value={band} onChange={setBand} />
        </CardAction>
      </CardHeader>
      <CardContent>
        {error && <ErrorState error={error} />}
        {isPending && <Skeleton className="h-64 w-full" />}
        {data && (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Raised</TableHead>
                <TableHead>Address</TableHead>
                <TableHead>Reasons</TableHead>
                <TableHead>Risk</TableHead>
                <TableHead className="text-right">Value</TableHead>
                <TableHead>Investigation</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.items.map((alert) => (
                <TableRow
                  key={alert.id}
                  className="cursor-pointer"
                  onClick={() => navigate(`/alerts/${alert.id}`)}
                >
                  <TableCell className="text-muted-foreground">
                    <Link
                      to={`/alerts/${alert.id}`}
                      onClick={(e) => e.stopPropagation()}
                      className="hover:underline"
                    >
                      {timeAgo(alert.created_at)}
                    </Link>
                  </TableCell>
                  <TableCell onClick={(e) => e.stopPropagation()}>
                    <HexLink value={alert.address} kind="address" />
                  </TableCell>
                  <TableCell>
                    <ReasonBadges reasons={alert.reasons} />
                  </TableCell>
                  <TableCell>
                    <RiskBadge band={alert.risk_band} score={alert.risk_score} />
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums">
                    {formatUsd(alert.value_usd)}
                  </TableCell>
                  <TableCell>
                    <StatusBadge status={alert.investigation_status} />
                  </TableCell>
                </TableRow>
              ))}
              {data.items.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    No open alerts.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  )
}

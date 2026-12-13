import { X } from 'lucide-react'
import { ApiError } from '@/api/errors'
import { useAddressRisk } from '@/api/queries'
import type { AddressRisk } from '@/api/types'
import { RiskBadge } from '@/components/badges'
import { ErrorState, HexLink } from '@/components/common'
import { GrowBar } from '@/components/motion'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { ScoreRing } from './ScoreRing'

export function RiskDetails({ risk }: { risk: AddressRisk }) {
  // Bars compare factors with each other; the largest contribution fills its track.
  const largest = Math.max(Number.EPSILON, ...risk.top_factors.map((f) => Math.abs(f.contribution)))
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-4">
        <ScoreRing score={risk.score} band={risk.band} />
        <div className="flex flex-col items-start gap-1">
          <RiskBadge band={risk.band} />
          <span className="text-xs text-muted-foreground">model {risk.model_version}</span>
        </div>
      </div>
      <section>
        <h3 className="mb-2 text-xs font-medium text-muted-foreground uppercase">List hits</h3>
        {risk.list_hits.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Not on OFAC SDN or ScamSniffer. Not being listed doesn't prove an address is clean.
          </p>
        ) : (
          <ul className="flex flex-col gap-1">
            {risk.list_hits.map((hit, i) => (
              <li key={`${hit.list}-${i}`} className="flex items-center gap-2 text-sm">
                <Badge className="bg-signal text-signal-foreground">
                  {hit.list === 'ofac_sdn' ? 'OFAC SDN' : 'ScamSniffer'}
                </Badge>
                {hit.label ?? 'Unlabelled entry'}
                <span className="text-xs text-muted-foreground">list of {hit.list_date}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3 className="mb-2 text-xs font-medium text-muted-foreground uppercase">Top factors</h3>
        <ul className="flex flex-col gap-2">
          {risk.top_factors.map((f) => (
            <li key={f.feature} className="flex flex-col gap-1 text-sm">
              <div className="flex items-start justify-between gap-3">
                <span>{f.description}</span>
                <span
                  className={`font-mono tabular-nums ${f.contribution > 0 ? 'text-signal' : 'text-muted-foreground'}`}
                >
                  {f.contribution > 0 ? '+' : ''}
                  {f.contribution.toFixed(2)}
                </span>
              </div>
              {/* Signal: raises the risk; muted: lowers it. */}
              <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                <GrowBar
                  fraction={Math.abs(f.contribution) / largest}
                  className={f.contribution > 0 ? 'bg-signal' : 'bg-muted-foreground'}
                />
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

// The risk endpoint lands with ML scoring (PR-01); until then, and for unscored addresses, it 404s.
const isNotFound = (error: Error) => error instanceof ApiError && error.status === 404

export function AddressRiskPanel({ address, onClose }: { address: string; onClose: () => void }) {
  const { data, error, isPending } = useAddressRisk(address)
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Address risk <HexLink value={address} kind="address" />
        </CardTitle>
        <CardAction>
          <Button size="icon-sm" variant="ghost" onClick={onClose} aria-label="Close">
            <X />
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        {error && isNotFound(error) && (
          <p className="text-sm text-muted-foreground">
            ML scoring isn't available for this address yet.
          </p>
        )}
        {error && !isNotFound(error) && <ErrorState error={error} />}
        {isPending && <Skeleton className="h-48 w-full" />}
        {data && <RiskDetails risk={data} />}
      </CardContent>
    </Card>
  )
}

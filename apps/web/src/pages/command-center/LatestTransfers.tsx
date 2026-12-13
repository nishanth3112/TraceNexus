import { AnimatePresence, motion } from 'motion/react'
import { Link } from 'react-router'
import { useLatestTransfers } from '@/api/queries'
import type { Transaction } from '@/api/types'
import { ErrorState, HexLink } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatTokenAmount, formatUsd, timeAgo } from '@/lib/format'
import { enter, usePrefersReducedMotion } from '@/lib/motion'

function TransferRow({ tx }: { tx: Transaction }) {
  return (
    <>
      <span className="w-16 shrink-0 text-xs text-muted-foreground">{timeAgo(tx.block_time)}</span>
      <span className="flex min-w-0 flex-1 items-center gap-1.5">
        <HexLink value={tx.from_address} kind="address" />
        <span aria-hidden className="text-muted-foreground">
          →
        </span>
        <HexLink value={tx.to_address} kind="address" />
      </span>
      <span className="font-mono text-sm tabular-nums">
        {formatTokenAmount(tx.value, tx.decimals)}{' '}
        <span className="text-muted-foreground">{tx.token}</span>
      </span>
      <span className="w-24 text-right font-mono text-sm tabular-nums">
        {formatUsd(tx.value_usd)}
      </span>
      <span className="w-16 text-right">
        {tx.alert_id && (
          <Link to={`/alerts/${tx.alert_id}`}>
            <Badge className="bg-signal text-signal-foreground">Flagged</Badge>
          </Link>
        )}
      </span>
    </>
  )
}

// Polls every 10 s (React Query pauses it while the tab is hidden); new rows slide in on top.
export function LatestTransfers() {
  const { data, error, isPending } = useLatestTransfers()
  const reduce = usePrefersReducedMotion()
  return (
    <Card>
      <CardHeader>
        <CardTitle>Latest transfers</CardTitle>
        <CardDescription>
          The 8 newest ingested transfers, refreshed every 10 seconds.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {error && <ErrorState error={error} />}
        {isPending && <Skeleton className="h-40 w-full" />}
        {data && (
          <ul className="flex flex-col divide-y">
            <AnimatePresence initial={false}>
              {data.items.map((tx) => (
                <motion.li
                  key={tx.id}
                  layout
                  {...enter(reduce)}
                  className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2"
                >
                  <TransferRow tx={tx} />
                </motion.li>
              ))}
            </AnimatePresence>
            {data.items.length === 0 && (
              <li className="py-2 text-sm text-muted-foreground">No transfers ingested yet.</li>
            )}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { useTransactions } from '@/api/queries'
import type { TransactionFilters as Filters } from '@/api/types'
import { ErrorState, PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { spring, usePrefersReducedMotion } from '@/lib/motion'
import { AddressRiskPanel } from './AddressRiskPanel'
import { TransactionFilters } from './TransactionFilters'
import { TransactionTable } from './TransactionTable'

// Slides in from the right and leaves faster; under reduced motion it just appears and goes.
function RiskDrawer({ address, onClose }: { address: string | null; onClose: () => void }) {
  const reduce = usePrefersReducedMotion()
  return (
    <AnimatePresence>
      {address && (
        <motion.div
          key="address-risk"
          className="shrink-0 lg:sticky lg:top-6 lg:w-96"
          initial={reduce ? false : { opacity: 0, x: 32 }}
          animate={{ opacity: 1, x: 0 }}
          exit={reduce ? undefined : { opacity: 0, x: 32, transition: { duration: 0.15 } }}
          transition={spring.panel}
        >
          <AddressRiskPanel address={address} onClose={onClose} />
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function TransactionExplorer() {
  const [filters, setFilters] = useState<Filters>({})
  const [selected, setSelected] = useState<string | null>(null)
  const query = useTransactions(filters)
  const rows = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Transaction Explorer"
        description="ETH, USDT and USDC transfers from the rolling window, newest first. Click an address to see its risk."
      />
      <TransactionFilters onApply={setFilters} />
      {/* Flex, not a grid: the layout mustn't change while the panel plays its exit. */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
        <Card className="min-w-0 flex-1">
          <CardContent>
            {query.error && <ErrorState error={query.error} />}
            {query.isPending && <Skeleton className="h-96 w-full" />}
            {query.data && <TransactionTable rows={rows} onSelectAddress={setSelected} />}
            {query.hasNextPage && (
              <div className="mt-4 flex justify-center">
                <Button
                  variant="outline"
                  onClick={() => query.fetchNextPage()}
                  disabled={query.isFetchingNextPage}
                >
                  {query.isFetchingNextPage ? 'Loading…' : 'Load more'}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
        <RiskDrawer address={selected} onClose={() => setSelected(null)} />
      </div>
    </div>
  )
}

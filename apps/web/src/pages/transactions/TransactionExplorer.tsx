import { useState } from 'react'
import { useTransactions } from '@/api/queries'
import type { TransactionFilters as Filters } from '@/api/types'
import { ErrorState, PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { AddressRiskPanel } from './AddressRiskPanel'
import { TransactionFilters } from './TransactionFilters'
import { TransactionTable } from './TransactionTable'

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
      <div className={selected ? 'grid items-start gap-4 lg:grid-cols-[1fr_24rem]' : ''}>
        <Card>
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
        {selected && <AddressRiskPanel address={selected} onClose={() => setSelected(null)} />}
      </div>
    </div>
  )
}

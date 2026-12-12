import { useAudit } from '@/api/investigations'
import { ErrorState } from '@/components/common'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatTime, humanize } from '@/lib/format'

export function AuditLog({ investigationId }: { investigationId: string }) {
  const { data, error, isPending } = useAudit(investigationId)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Audit log</CardTitle>
      </CardHeader>
      <CardContent>
        {error && <ErrorState error={error} />}
        {isPending && <Skeleton className="h-20 w-full" />}
        {data && (
          <ol className="flex flex-col gap-2 text-sm">
            {data.items.map((entry) => (
              <li key={entry.id} className="border-l-2 pl-3">
                <div className="flex flex-wrap gap-x-2 text-xs text-muted-foreground">
                  <span>{formatTime(entry.created_at)}</span>
                  <span>
                    {entry.actor}
                    {entry.role ? ` (${entry.role})` : ''}
                  </span>
                </div>
                <p>
                  <span className="font-medium">{humanize(entry.action)}</span>: {entry.detail}
                </p>
              </li>
            ))}
            {data.items.length === 0 && <li className="text-muted-foreground">No entries yet.</li>}
          </ol>
        )}
      </CardContent>
    </Card>
  )
}

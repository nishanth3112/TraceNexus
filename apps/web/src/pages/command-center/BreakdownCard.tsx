import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatCount } from '@/lib/format'

export interface BreakdownRow {
  label: string
  value: number
  barClass?: string
}

export function BreakdownCard({ title, rows }: { title: string; rows: BreakdownRow[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {rows.map((row) => (
          <div key={row.label} className="flex items-center gap-3">
            <span className="w-28 shrink-0 truncate text-sm text-muted-foreground">
              {row.label}
            </span>
            <div className="h-2 min-w-8 flex-1 overflow-hidden rounded-full bg-muted">
              <div
                className={row.barClass ?? 'h-full bg-primary'}
                style={{ width: `${(row.value / max) * 100}%` }}
              />
            </div>
            <span className="w-10 shrink-0 text-right text-sm tabular-nums">
              {formatCount(row.value)}
            </span>
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

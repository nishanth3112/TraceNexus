import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatCount } from '@/lib/format'

export interface BreakdownRow {
  label: string
  value: number
  barClass?: string
}

interface Props {
  title: string
  rows: BreakdownRow[]
  wide?: boolean // longer labels, such as routing reasons
}

export function BreakdownCard({ title, rows, wide = false }: Props) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {rows.map((row) => (
          <div key={row.label} className="flex items-center gap-3">
            <span
              className={`${wide ? 'w-56' : 'w-28'} shrink-0 truncate text-sm text-muted-foreground`}
              title={row.label}
            >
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

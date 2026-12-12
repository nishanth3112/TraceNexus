import { ExternalLink } from 'lucide-react'
import type { Evidence, InvestigationReport, RiskBand } from '@/api/types'
import { RiskBadge } from '@/components/badges'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { humanize, RECOMMENDATION_LABELS } from '@/lib/format'
import { EvidenceChips } from './EvidenceChip'

function EvidenceItem({ item }: { item: Evidence }) {
  const citation = item.kind === 'policy_chunk'
  return (
    <li id={`evidence-${item.id}`} className="scroll-mt-20 rounded-md border p-3">
      <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-mono font-semibold">{item.id}</span>
        <Badge variant={citation ? 'default' : 'secondary'}>
          {citation ? 'Policy citation' : humanize(item.kind)}
        </Badge>
        <span className="text-muted-foreground">{item.source}</span>
        {item.url && (
          <a href={item.url} target="_blank" rel="noreferrer" aria-label="Open source">
            <ExternalLink className="size-3" />
          </a>
        )}
      </div>
      <p className={citation ? 'border-l-2 pl-2 text-sm italic' : 'text-sm'}>{item.summary}</p>
    </li>
  )
}

interface Props {
  report: InvestigationReport
  mlBand: RiskBand | null
}

export function ReportPanel({ report, mlBand }: Props) {
  const known = new Set(report.evidence.map((e) => e.id))
  return (
    <Card>
      <CardHeader>
        <CardTitle>Agents' report</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <div className="flex flex-wrap items-center gap-3">
          <Badge
            className="h-7 px-3 text-sm"
            variant={report.recommendation === 'escalate' ? 'destructive' : 'default'}
          >
            Recommendation: {RECOMMENDATION_LABELS[report.recommendation]}
          </Badge>
          <span className="flex items-center gap-1 text-sm text-muted-foreground">
            Agents' risk <RiskBadge band={report.risk_band} />
          </span>
          {report.risk_band !== mlBand && (
            <span className="text-xs text-muted-foreground">
              ({mlBand ? `ML model said ${mlBand}` : 'no ML score yet'})
            </span>
          )}
        </div>
        <p className="text-sm">{report.summary}</p>
        <section>
          <h3 className="mb-2 text-xs font-medium text-muted-foreground uppercase">Claims</h3>
          <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm">
            {report.claims.map((claim, i) => (
              <li key={i}>
                {claim.text}
                <EvidenceChips ids={claim.evidence_ids} known={known} />
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h3 className="mb-2 text-xs font-medium text-muted-foreground uppercase">Evidence</h3>
          <ol className="flex flex-col gap-2">
            {report.evidence.map((item) => (
              <EvidenceItem key={item.id} item={item} />
            ))}
          </ol>
        </section>
      </CardContent>
    </Card>
  )
}

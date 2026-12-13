import { ExternalLink } from 'lucide-react'
import { motion } from 'motion/react'
import type { Evidence, InvestigationReport, RiskBand } from '@/api/types'
import { RecommendationBadge, RiskBadge } from '@/components/badges'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { humanize } from '@/lib/format'
import { enter, usePrefersReducedMotion } from '@/lib/motion'
import { EvidenceChips } from './EvidenceChip'

function EvidenceItem({ item, index }: { item: Evidence; index: number }) {
  const citation = item.kind === 'policy_chunk'
  const reduce = usePrefersReducedMotion()
  return (
    <motion.li
      id={`evidence-${item.id}`}
      {...enter(reduce, index)}
      className="scroll-mt-20 rounded-md border p-3 data-highlighted:border-ice data-highlighted:bg-ice/10"
    >
      <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-mono font-semibold text-ice">{item.id}</span>
        <Badge variant={citation ? 'outline' : 'secondary'}>
          {citation ? 'Policy citation' : humanize(item.kind)}
        </Badge>
        <span className="break-all text-muted-foreground">{item.source}</span>
        {item.url && (
          <a
            href={item.url}
            target="_blank"
            rel="noreferrer"
            aria-label="Open source"
            className="text-ice"
          >
            <ExternalLink className="size-3" />
          </a>
        )}
      </div>
      <p className={citation ? 'border-l-2 pl-2 text-sm italic' : 'text-sm'}>{item.summary}</p>
    </motion.li>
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
          <span className="flex items-center gap-2 text-sm text-muted-foreground">
            Recommendation <RecommendationBadge value={report.recommendation} />
          </span>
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
            {report.evidence.map((item, i) => (
              <EvidenceItem key={item.id} item={item} index={i} />
            ))}
          </ol>
        </section>
      </CardContent>
    </Card>
  )
}

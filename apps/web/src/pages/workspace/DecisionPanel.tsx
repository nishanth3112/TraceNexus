import { motion } from 'motion/react'
import { useState } from 'react'
import { useDecision } from '@/api/investigations'
import type { DecisionChoice, Investigation } from '@/api/types'
import { useSession } from '@/auth/session'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { formatTime, RECOMMENDATION_LABELS } from '@/lib/format'
import { enter, usePrefersReducedMotion } from '@/lib/motion'

const NOTE_MAX = 2000

// justNow: the analyst decided in this session, so the result slides in with a confirmation.
function Decided({ investigation, justNow }: { investigation: Investigation; justNow: boolean }) {
  const d = investigation.decision!
  const reduce = usePrefersReducedMotion()
  return (
    <motion.div
      {...(justNow ? enter(reduce) : { initial: false })}
      role={justNow ? 'status' : undefined}
      className="flex flex-col gap-2 text-sm"
    >
      {justNow && <p className="font-medium text-ice">Decision recorded.</p>}
      <div className="flex items-center gap-2">
        <Badge
          className={
            d.decision === 'approve' ? 'bg-ice text-background' : 'bg-muted text-muted-foreground'
          }
        >
          {d.decision === 'approve' ? 'Approved' : 'Rejected (overridden)'}
        </Badge>
        <span className="text-muted-foreground">
          by {d.decided_by}, {formatTime(d.decided_at)}
        </span>
      </div>
      {d.note && <p className="rounded-md bg-muted p-2">{d.note}</p>}
    </motion.div>
  )
}

// Only an analyst decides, and only while the case is awaiting review (contract 4.7).
export function DecisionPanel({ investigation }: { investigation: Investigation }) {
  const session = useSession()
  const decide = useDecision(investigation.alert_id, investigation.id)
  const [note, setNote] = useState('')
  const recommendation = investigation.report?.recommendation
  const isAnalyst = session?.role === 'analyst'
  const open = investigation.status === 'awaiting_review'

  const submit = (decision: DecisionChoice) =>
    decide.mutate({ decision, note: note.trim() || null })

  return (
    <Card>
      <CardHeader>
        <CardTitle>Analyst decision</CardTitle>
        <CardDescription>
          {recommendation
            ? `Approve accepts "${RECOMMENDATION_LABELS[recommendation]}". Reject overrides it.`
            : 'The decision opens once the agents finish their report.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {investigation.decision && (
          <Decided investigation={investigation} justNow={decide.isSuccess} />
        )}
        {open && !isAnalyst && (
          <p className="text-sm text-muted-foreground">Signed in as a viewer: read-only.</p>
        )}
        {open && isAnalyst && (
          <>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="decision-note">Note (optional)</Label>
              <Textarea
                id="decision-note"
                value={note}
                maxLength={NOTE_MAX}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Confirmed SDN match; escalating to the BSA officer."
                rows={3}
              />
              <span className="self-end text-xs text-muted-foreground tabular-nums">
                {note.length}/{NOTE_MAX}
              </span>
            </div>
            {decide.error && <p className="text-sm text-destructive">{decide.error.message}</p>}
            <div className="flex gap-2">
              <Button
                className="min-h-11 px-4"
                onClick={() => submit('approve')}
                disabled={decide.isPending}
              >
                Approve
              </Button>
              <Button
                variant="outline"
                className="min-h-11 px-4"
                onClick={() => submit('reject')}
                disabled={decide.isPending}
              >
                Reject
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}

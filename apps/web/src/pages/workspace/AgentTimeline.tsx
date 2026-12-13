import { CheckCircle2, Circle, Loader2 } from 'lucide-react'
import type { AgentName, InvestigationEvent, InvestigationStatus } from '@/api/types'
import { StatusBadge } from '@/components/badges'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { AGENT_LABELS, humanize } from '@/lib/format'

const AGENTS: AgentName[] = ['risk_triage', 'behavioral', 'evidence_policy', 'decision_review']

type StepState = 'pending' | 'running' | 'done'

function stepState(agent: AgentName, events: InvestigationEvent[]): StepState {
  const mine = events.filter((e) => e.agent === agent)
  if (mine.some((e) => e.type === 'agent_finished')) return 'done'
  return mine.length ? 'running' : 'pending'
}

const ICONS = {
  pending: <Circle className="size-4 text-muted-foreground" />,
  running: <Loader2 className="size-4 animate-spin text-ice motion-reduce:animate-none" />,
  done: <CheckCircle2 className="size-4 text-ice" />,
}

// model_call events carry {model, reason, fallback, cost_usd} (contract 3, AgentEvent).
function ModelCallDetails({ data }: { data: Record<string, unknown> }) {
  const cost = typeof data.cost_usd === 'number' ? `$${data.cost_usd.toFixed(4)}` : null
  return (
    <span className="ml-1 inline-flex flex-wrap gap-1">
      {typeof data.model === 'string' && <Badge variant="outline">{data.model}</Badge>}
      {data.fallback === true && <Badge className="bg-amber/12 text-amber">fallback</Badge>}
      {typeof data.reason === 'string' && (
        <span className="text-xs text-muted-foreground">{data.reason}</span>
      )}
      {cost && <span className="font-mono text-xs text-muted-foreground tabular-nums">{cost}</span>}
    </span>
  )
}

function EventLine({ event }: { event: InvestigationEvent }) {
  return (
    <li className="text-xs">
      <span className="text-muted-foreground">{humanize(event.type)}:</span> {event.message}
      {event.type === 'model_call' && <ModelCallDetails data={event.data} />}
    </li>
  )
}

interface Props {
  events: InvestigationEvent[]
  status: InvestigationStatus
}

export function AgentTimeline({ events, status }: Props) {
  const statusEvents = events.filter((e) => e.agent === null)
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Agent timeline <StatusBadge status={status} />
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col gap-4">
          {AGENTS.map((agent) => {
            const state = stepState(agent, events)
            const mine = events.filter((e) => e.agent === agent)
            return (
              <li key={agent} className="flex gap-3">
                <div className="pt-0.5">{ICONS[state]}</div>
                <div className="min-w-0 flex-1">
                  <p
                    className={
                      state === 'pending' ? 'text-sm text-muted-foreground' : 'text-sm font-medium'
                    }
                  >
                    {AGENT_LABELS[agent]}
                  </p>
                  {mine.length > 0 && (
                    <ul className="mt-1 flex flex-col gap-1">
                      {mine.map((e) => (
                        <EventLine key={e.seq} event={e} />
                      ))}
                    </ul>
                  )}
                </div>
              </li>
            )
          })}
        </ol>
        {statusEvents.length > 0 && (
          <p className="mt-4 text-xs text-muted-foreground">
            {statusEvents.map((e) => e.message).join(' → ')}
          </p>
        )}
      </CardContent>
    </Card>
  )
}

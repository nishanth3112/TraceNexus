import { CheckCircle2, Circle, Loader2 } from 'lucide-react'
import { motion } from 'motion/react'
import type { AgentName, InvestigationEvent, InvestigationStatus } from '@/api/types'
import { StatusBadge } from '@/components/badges'
import { GrowBar } from '@/components/motion'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { AGENT_LABELS, formatLatency, humanize, parseUtc } from '@/lib/format'
import { spring } from '@/lib/motion'

const AGENTS: AgentName[] = ['risk_triage', 'behavioral', 'evidence_policy', 'decision_review']

type StepState = 'pending' | 'running' | 'done'

function stepState(mine: InvestigationEvent[]): StepState {
  if (mine.some((e) => e.type === 'agent_finished')) return 'done'
  return mine.length ? 'running' : 'pending'
}

// From the agent's own agent_started and agent_finished timestamps; null until it finishes.
function durationMs(mine: InvestigationEvent[]): number | null {
  const started = mine.find((e) => e.type === 'agent_started')
  const finished = mine.find((e) => e.type === 'agent_finished')
  if (!started || !finished) return null
  const ms = parseUtc(finished.created_at) - parseUtc(started.created_at)
  return Number.isNaN(ms) || ms < 0 ? null : ms
}

function StepIcon({ state }: { state: StepState }) {
  if (state === 'pending') return <Circle className="size-4 text-muted-foreground" />
  if (state === 'running') {
    return <Loader2 className="size-4 animate-spin text-ice motion-reduce:animate-none" />
  }
  return (
    <motion.span
      className="inline-flex"
      initial={{ scale: 0 }}
      animate={{ scale: 1 }}
      transition={spring.snap}
    >
      <CheckCircle2 className="size-4 text-ice" />
    </motion.span>
  )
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

function Step({ agent, events }: { agent: AgentName; events: InvestigationEvent[] }) {
  const mine = events.filter((e) => e.agent === agent)
  const state = stepState(mine)
  const ms = durationMs(mine)
  return (
    <li className="flex gap-3">
      <div className="pt-0.5">
        <StepIcon state={state} />
      </div>
      <div className="min-w-0 flex-1">
        <p className="flex items-baseline justify-between gap-2 text-sm">
          <span className={state === 'pending' ? 'text-muted-foreground' : 'font-medium'}>
            {AGENT_LABELS[agent]}
          </span>
          {ms !== null && (
            <span className="font-mono text-xs text-muted-foreground">{formatLatency(ms)}</span>
          )}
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
}

function Progress({ events }: { events: InvestigationEvent[] }) {
  const done = AGENTS.filter((a) =>
    events.some((e) => e.agent === a && e.type === 'agent_finished'),
  )
  return (
    <div
      role="progressbar"
      aria-label="Agents finished"
      aria-valuemin={0}
      aria-valuemax={AGENTS.length}
      aria-valuenow={done.length}
      className="h-1 overflow-hidden rounded-full bg-muted"
    >
      <GrowBar fraction={done.length / AGENTS.length} className="bg-ice" />
    </div>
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
      <CardContent className="flex flex-col gap-4">
        <Progress events={events} />
        <ol className="flex flex-col gap-4">
          {AGENTS.map((agent) => (
            <Step key={agent} agent={agent} events={events} />
          ))}
        </ol>
        {statusEvents.length > 0 && (
          <p className="text-xs text-muted-foreground">
            {statusEvents.map((e) => e.message).join(' → ')}
          </p>
        )}
      </CardContent>
    </Card>
  )
}

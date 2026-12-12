import type { IntelligenceSummary, ModelUsage } from '@/api/types'

// Same models and routing reasons as the agent timeline mock (report.ts).
const models: ModelUsage[] = [
  {
    model: 'gemini-3.5-flash-lite',
    provider: 'google',
    calls: 46,
    input_tokens: 231_000,
    output_tokens: 44_500,
    cost_usd: 0.552,
    avg_latency_ms: 4100,
    errors: 1,
  },
  {
    model: 'qwen/qwen3-32b',
    provider: 'openrouter',
    calls: 92,
    input_tokens: 276_000,
    output_tokens: 53_000,
    cost_usd: 0.0368,
    avg_latency_ms: 2600,
    errors: 3,
  },
  {
    model: 'meta-llama/llama-3.3-70b-instruct',
    provider: 'openrouter',
    calls: 46,
    input_tokens: 92_000,
    output_tokens: 13_000,
    cost_usd: 0.0138,
    avg_latency_ms: 1500,
    errors: 0,
  },
]

const sum = (pick: (m: ModelUsage) => number) => models.reduce((total, m) => total + pick(m), 0)

export const intelligenceSummary: IntelligenceSummary = {
  total_calls: sum((m) => m.calls),
  total_cost_usd: sum((m) => m.cost_usd),
  fallback_rate: 0.03,
  models,
  routing_reasons: [
    { reason: 'tool calls', calls: 46 },
    { reason: 'task=policy: structured summary', calls: 41 },
    { reason: 'task=decision: strongest reasoning', calls: 44 },
    { reason: 'task=triage: short output', calls: 46 },
    { reason: 'fallback: primary rate-limited', calls: 7 },
  ],
  // rules_ml is the measured PR-09 baseline; the agent rows are placeholders until the live run.
  latest_eval: {
    run_at: '2026-12-12T16:00:00Z',
    scenario_count: 20,
    setups: [
      {
        setup: 'rules_ml',
        accuracy: 0.85,
        citation_rate: null,
        avg_cost_usd: 0,
        avg_latency_ms: 0,
      },
      {
        setup: 'agents_routed',
        accuracy: 0.95,
        citation_rate: 0.97,
        avg_cost_usd: 0.0148,
        avg_latency_ms: 38_000,
      },
      {
        setup: 'agents_single',
        accuracy: 0.9,
        citation_rate: 0.95,
        avg_cost_usd: 0.0412,
        avg_latency_ms: 46_000,
      },
    ],
  },
}

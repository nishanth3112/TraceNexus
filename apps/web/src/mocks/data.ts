import type { AddressRisk, Alert, AlertReason, RiskBand, Token, Transaction } from '@/api/types'

// Deterministic fake data shaped exactly like docs/api_contracts.md. Not real chain data.

function mulberry32(seed: number) {
  let a = seed
  return () => {
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const rand = mulberry32(42)
const pick = <T>(items: readonly T[]): T => items[Math.floor(rand() * items.length)]

function hex(length: number): string {
  let out = ''
  for (let i = 0; i < length; i++) out += Math.floor(rand() * 16).toString(16)
  return out
}

function uuid(): string {
  const h = hex(32)
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-a${h.slice(17, 20)}-${h.slice(20)}`
}

const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z')

const ETH_USD = 3000
const NOW = Date.now()
const WINDOW_MS = 48 * 3600 * 1000

const addresses = Array.from({ length: 40 }, () => `0x${hex(40)}`)
const sanctioned = new Set(addresses.slice(0, 3))
const scams = new Set(addresses.slice(3, 9))

function toBaseUnits(usd: number, token: Token): { value: string; decimals: number } {
  if (token === 'ETH') {
    const microEth = BigInt(Math.round((usd / ETH_USD) * 1e6))
    return { value: (microEth * 10n ** 12n).toString(), decimals: 18 }
  }
  return { value: BigInt(Math.round(usd * 1e6)).toString(), decimals: 6 }
}

function randomUsd(): number {
  const r = rand()
  if (r < 0.6) return Math.round(rand() * 5_000 * 100) / 100
  if (r < 0.9) return Math.round(5_000 + rand() * 95_000)
  return Math.round(100_000 + rand() * 900_000)
}

export function scoreFor(address: string): { score: number; band: RiskBand } {
  const seed = parseInt(address.slice(2, 10), 16)
  // List membership is not a model feature, so listed addresses can score low too.
  const score = mulberry32(seed)()
  const rounded = Math.round(score * 100) / 100
  const band: RiskBand = rounded >= 0.85 ? 'high' : rounded >= 0.5 ? 'medium' : 'low'
  return { score: rounded, band }
}

function reasonsFor(address: string): AlertReason[] {
  const reasons: AlertReason[] = []
  if (sanctioned.has(address)) reasons.push('sanctioned_counterparty')
  if (scams.has(address)) reasons.push('scam_counterparty')
  if (scoreFor(address).band === 'high') reasons.push('ml_high_risk')
  return reasons
}

function buildTransaction(index: number): Transaction {
  const token = pick<Token>(['ETH', 'USDT', 'USDT', 'USDC'])
  const usd = randomUsd()
  return {
    id: uuid(),
    tx_hash: `0x${hex(64)}`,
    log_index: token === 'ETH' ? null : Math.floor(rand() * 300),
    block_number: 23_950_400 - index * 12,
    block_time: iso(NOW - (index / 160) * WINDOW_MS - rand() * 60_000),
    from_address: pick(addresses),
    to_address: pick(addresses),
    token,
    ...toBaseUnits(usd, token),
    value_usd: usd,
    alert_id: null,
  }
}

function flaggedSide(tx: Transaction): string | null {
  if (reasonsFor(tx.to_address).length) return tx.to_address
  if (reasonsFor(tx.from_address).length) return tx.from_address
  return null
}

const STATUSES: (Alert['investigation_status'] | null)[] = [
  null,
  null,
  null,
  'awaiting_review',
  'running',
  'approved',
  'rejected',
]

export const transactions: Transaction[] = []
export const alerts: Alert[] = []

for (let i = 0; i < 160; i++) {
  const tx = buildTransaction(i)
  const address = flaggedSide(tx)
  if (address) {
    const { score, band } = scoreFor(address)
    const status = pick(STATUSES)
    const reasons = reasonsFor(address)
    // Like the real API before PR-01: some listed addresses have no ML score yet.
    const listed = reasons.some((r) => r !== 'ml_high_risk')
    const unscored = listed && rand() < 0.35
    const alert: Alert = {
      id: uuid(),
      created_at: iso(Date.parse(tx.block_time) + 5_000),
      transaction_id: tx.id,
      tx_hash: tx.tx_hash,
      address,
      reasons: unscored ? reasons.filter((r) => r !== 'ml_high_risk') : reasons,
      risk_score: unscored ? null : score,
      risk_band: unscored ? null : band,
      value_usd: tx.value_usd,
      investigation_id: status ? uuid() : null,
      investigation_status: status,
    }
    tx.alert_id = alert.id
    alerts.push(alert)
  }
  transactions.push(tx)
}

const FACTORS = [
  ['zero_value_token_share', 'of token transfers are zero-value'],
  ['new_counterparty_share', 'of transfers go to brand-new addresses'],
  ['contract_call_share', 'of transactions are contract calls'],
  ['unique_counterparty_share', 'of counterparties appear only once'],
  ['high_value_share', 'of transfers are above $10k'],
] as const

export function addressRisk(address: string): AddressRisk {
  const { score, band } = scoreFor(address)
  const r = mulberry32(parseInt(address.slice(10, 18), 16))
  const top_factors = FACTORS.map(([feature, text]) => {
    const value = Math.round(r() * 100) / 100
    return {
      feature,
      value,
      contribution: Math.round((r() - 0.3) * score * 50) / 100,
      description: `${Math.round(value * 100)}% ${text}`,
    }
  }).sort((a, b) => b.contribution - a.contribution)
  const list_hits = [
    ...(sanctioned.has(address)
      ? [
          {
            address,
            list: 'ofac_sdn' as const,
            label: 'Example SDN entity',
            list_date: '2026-12-09',
          },
        ]
      : []),
    ...(scams.has(address)
      ? [
          {
            address,
            list: 'scamsniffer' as const,
            label: 'Wallet drainer',
            list_date: '2026-12-10',
          },
        ]
      : []),
  ]
  return {
    address,
    score,
    band,
    top_factors,
    list_hits,
    model_version: 'lgbm-mock',
    scored_at: iso(NOW),
  }
}

export const lastIngestedAt = iso(NOW - 20_000)

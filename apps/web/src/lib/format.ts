import type { AlertReason } from '@/api/types'

// Display helpers. Token values are base-unit strings, so format them with BigInt, never Number.

export function formatTokenAmount(value: string, decimals: number, maxFraction = 4): string {
  const raw = BigInt(value)
  const base = 10n ** BigInt(decimals)
  const whole = raw / base
  const fraction = (raw % base).toString().padStart(decimals, '0').slice(0, maxFraction)
  const trimmed = fraction.replace(/0+$/, '')
  const wholeText = whole.toLocaleString('en-US')
  // Keep dust distinguishable from a true zero-value transfer (an address-poisoning signal).
  if (raw > 0n && whole === 0n && !trimmed) return `<0.${'0'.repeat(maxFraction - 1)}1`
  return trimmed ? `${wholeText}.${trimmed}` : wholeText
}

const usdFormat = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 0,
})

export const formatUsd = (value: number | null) => (value === null ? '—' : usdFormat.format(value))

export const formatCount = (value: number) => value.toLocaleString('en-US')

export const shortHex = (value: string, head = 6, tail = 4) =>
  `${value.slice(0, head)}…${value.slice(-tail)}`

export function timeAgo(isoTime: string | null, now = Date.now()): string {
  const then = isoTime ? Date.parse(isoTime) : NaN
  if (Number.isNaN(then)) return '—'
  const seconds = Math.max(0, Math.floor((now - then) / 1000))
  if (seconds < 60) return `${seconds}s ago`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)}h ago`
  return `${Math.floor(seconds / 86_400)}d ago`
}

export const humanize = (value: string) =>
  value.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())

export const etherscanTx = (hash: string) => `https://etherscan.io/tx/${hash}`
export const etherscanAddress = (address: string) => `https://etherscan.io/address/${address}`

export const REASON_LABELS: Record<AlertReason, string> = {
  sanctioned_counterparty: 'Sanctioned',
  scam_counterparty: 'Scam',
  ml_high_risk: 'ML high risk',
}

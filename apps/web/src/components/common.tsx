import { ExternalLink } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { etherscanAddress, etherscanTx, shortHex } from '@/lib/format'

export function PageHeader({ title, description }: { title: string; description?: string }) {
  return (
    <div className="mb-6">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
    </div>
  )
}

export function StatCard({
  label,
  value,
  hint,
}: {
  label: string
  value: ReactNode
  hint?: string
}) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle className="text-sm font-normal text-muted-foreground">{label}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-semibold tabular-nums">{value}</div>
        {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      </CardContent>
    </Card>
  )
}

interface HexLinkProps {
  value: string
  kind: 'address' | 'tx'
  onClick?: () => void
}

export function HexLink({ value, kind, onClick }: HexLinkProps) {
  const href = kind === 'tx' ? etherscanTx(value) : etherscanAddress(value)
  return (
    <span className="inline-flex items-center gap-1 font-mono text-xs">
      {onClick ? (
        <button type="button" onClick={onClick} className="hover:underline" title={value}>
          {shortHex(value)}
        </button>
      ) : (
        <span title={value}>{shortHex(value)}</span>
      )}
      <a
        href={href}
        target="_blank"
        rel="noreferrer"
        aria-label="Open on Etherscan"
        className="text-muted-foreground hover:text-foreground"
      >
        <ExternalLink className="size-3" />
      </a>
    </span>
  )
}

export function ErrorState({ error }: { error: Error }) {
  return (
    <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">
      Couldn't load data: {error.message}
    </div>
  )
}

export function ComingSoon({ title, pr }: { title: string; pr: string }) {
  return (
    <div>
      <PageHeader title={title} />
      <div className="rounded-lg border border-dashed p-10 text-center text-sm text-muted-foreground">
        Lands in {pr}.
      </div>
    </div>
  )
}

export function NotFound() {
  return (
    <div>
      <PageHeader title="Page not found" />
      <Link to="/" className="text-sm underline underline-offset-2">
        Back to Command Center
      </Link>
    </div>
  )
}

import { useState, type FormEvent } from 'react'
import type { Token, TransactionFilters as Filters } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

const TOKENS = ['all', 'ETH', 'USDT', 'USDC'] as const
const TOKEN_ITEMS = TOKENS.map((t) => ({ value: t, label: t === 'all' ? 'All' : t }))
const ADDRESS_RE = /^0x[0-9a-fA-F]{40}$/

interface Props {
  onApply: (filters: Filters) => void
}

export function TransactionFilters({ onApply }: Props) {
  const [token, setToken] = useState<(typeof TOKENS)[number]>('all')
  const [address, setAddress] = useState('')
  const [minUsd, setMinUsd] = useState('')
  const [flagged, setFlagged] = useState(false)
  const addressInvalid = address !== '' && !ADDRESS_RE.test(address)

  function submit(e: FormEvent) {
    e.preventDefault()
    if (addressInvalid) return
    onApply({
      token: token === 'all' ? undefined : (token as Token),
      address: address ? address.toLowerCase() : undefined,
      min_usd: minUsd ? Number(minUsd) : undefined,
      flagged: flagged || undefined,
    })
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
      <div className="flex flex-col gap-1.5">
        <Label>Token</Label>
        <Select
          items={TOKEN_ITEMS}
          value={token}
          onValueChange={(v) => setToken(v as typeof token)}
        >
          <SelectTrigger className="w-28">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {TOKENS.map((t) => (
              <SelectItem key={t} value={t}>
                {t === 'all' ? 'All' : t}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="tx-address">Address (either side)</Label>
        <Input
          id="tx-address"
          placeholder="0x…"
          value={address}
          onChange={(e) => setAddress(e.target.value.trim())}
          aria-invalid={addressInvalid}
          className="w-96 max-w-full font-mono text-xs"
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="tx-min-usd">Min USD</Label>
        <Input
          id="tx-min-usd"
          type="number"
          min={0}
          placeholder="10000"
          value={minUsd}
          onChange={(e) => setMinUsd(e.target.value)}
          className="w-32"
        />
      </div>
      <Label className="flex h-8 items-center gap-2">
        <Checkbox checked={flagged} onCheckedChange={(c) => setFlagged(c === true)} />
        Flagged only
      </Label>
      <Button type="submit">Apply</Button>
    </form>
  )
}

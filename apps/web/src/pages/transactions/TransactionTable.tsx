import { motion } from 'motion/react'
import { Link } from 'react-router'
import type { Transaction } from '@/api/types'
import { HexLink } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatTokenAmount, formatUsd, timeAgo } from '@/lib/format'
import { enter, usePrefersReducedMotion } from '@/lib/motion'

// Rows enter with a short stagger when they mount: on load, after a filter change, on Load more.
const MotionRow = motion.create(TableRow)

interface Props {
  rows: Transaction[]
  onSelectAddress: (address: string) => void
}

export function TransactionTable({ rows, onSelectAddress }: Props) {
  const reduce = usePrefersReducedMotion()
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Time</TableHead>
          <TableHead>Tx</TableHead>
          <TableHead>From</TableHead>
          <TableHead>To</TableHead>
          <TableHead className="text-right">Amount</TableHead>
          <TableHead className="text-right">USD</TableHead>
          <TableHead>Alert</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((tx, i) => (
          <MotionRow key={tx.id} {...enter(reduce, i)}>
            <TableCell className="text-muted-foreground" title={tx.block_time}>
              {timeAgo(tx.block_time)}
            </TableCell>
            <TableCell>
              <HexLink value={tx.tx_hash} kind="tx" />
            </TableCell>
            <TableCell>
              <HexLink
                value={tx.from_address}
                kind="address"
                onClick={() => onSelectAddress(tx.from_address)}
              />
            </TableCell>
            <TableCell>
              <HexLink
                value={tx.to_address}
                kind="address"
                onClick={() => onSelectAddress(tx.to_address)}
              />
            </TableCell>
            <TableCell className="text-right font-mono tabular-nums">
              {formatTokenAmount(tx.value, tx.decimals)}{' '}
              <span className="text-muted-foreground">{tx.token}</span>
            </TableCell>
            <TableCell className="text-right font-mono tabular-nums">
              {formatUsd(tx.value_usd)}
            </TableCell>
            <TableCell>
              {tx.alert_id ? (
                <Link to={`/alerts/${tx.alert_id}`}>
                  <Badge className="bg-signal text-signal-foreground">Flagged</Badge>
                </Link>
              ) : null}
            </TableCell>
          </MotionRow>
        ))}
        {rows.length === 0 && (
          <TableRow>
            <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
              No transfers match these filters.
            </TableCell>
          </TableRow>
        )}
      </TableBody>
    </Table>
  )
}

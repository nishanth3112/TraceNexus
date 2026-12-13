import { Send } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useState, type FormEvent } from 'react'
import { useChat } from '@/api/investigations'
import type { Investigation } from '@/api/types'
import { useSession } from '@/auth/session'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { enter, spring, usePrefersReducedMotion } from '@/lib/motion'
import { cn } from '@/lib/utils'
import { EvidenceChips } from './EvidenceChip'

// Status indicator while an answer is on its way; the dots stop under reduced motion.
function TypingDots() {
  return (
    <li className="flex gap-1 self-start rounded-lg bg-muted px-3 py-3" role="status">
      <span className="sr-only">Waiting for the answer</span>
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          aria-hidden
          className="size-1.5 animate-bounce rounded-full bg-muted-foreground motion-reduce:animate-none"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </li>
  )
}

// Chat is allowed once a report exists (contract 4.6). Answers cite the report's evidence IDs.
export function ChatPanel({ investigation }: { investigation: Investigation }) {
  const session = useSession()
  const chat = useChat(investigation.alert_id, investigation.id)
  const [message, setMessage] = useState('')
  const known = new Set(investigation.report?.evidence.map((e) => e.id) ?? [])
  const canChat = investigation.report !== null && session?.role === 'analyst'
  const reduce = usePrefersReducedMotion()

  function submit(e: FormEvent) {
    e.preventDefault()
    const text = message.trim()
    if (!text || chat.isPending) return
    chat.mutate(text, { onSuccess: () => setMessage('') })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Ask about this case</CardTitle>
        <CardDescription>
          Answers come only from the report's evidence. Chat can't change the case.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <ul className="flex max-h-80 flex-col gap-2 overflow-y-auto">
          <AnimatePresence initial={false}>
            {/* Chat is append-only, so the index is a stable key. */}
            {investigation.chat.map((m, i) => (
              <motion.li
                key={i}
                {...enter(reduce, 0, spring.snap)}
                className={cn(
                  'max-w-[90%] rounded-lg px-3 py-2 text-sm',
                  m.role === 'analyst'
                    ? 'self-end bg-primary text-primary-foreground'
                    : 'self-start bg-muted',
                )}
              >
                {m.content}
                {m.evidence_ids.length > 0 && <EvidenceChips ids={m.evidence_ids} known={known} />}
              </motion.li>
            ))}
          </AnimatePresence>
          {chat.isPending && <TypingDots />}
        </ul>
        {chat.error && <p className="text-sm text-destructive">{chat.error.message}</p>}
        <form onSubmit={submit} className="flex items-end gap-2">
          <Textarea
            aria-label="Question"
            placeholder={
              canChat
                ? 'Has this address received funds before?'
                : 'Available to analysts once the report is ready'
            }
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) submit(e)
            }}
            disabled={!canChat}
            rows={2}
          />
          <Button
            type="submit"
            size="icon"
            className="size-11"
            aria-label="Send"
            disabled={!canChat || chat.isPending || !message.trim()}
          >
            <Send />
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

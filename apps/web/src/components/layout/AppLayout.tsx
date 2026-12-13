import { useQueryClient } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { Suspense } from 'react'
import {
  Activity,
  BrainCircuit,
  LayoutDashboard,
  ListTree,
  LogOut,
  SearchCheck,
} from 'lucide-react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { USE_MOCKS } from '@/api/client'
import { clearSession, useSession } from '@/auth/session'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { enter, spring, usePrefersReducedMotion } from '@/lib/motion'
import { cn } from '@/lib/utils'

const NAV = [
  { to: '/', label: 'Command Center', icon: LayoutDashboard, end: true },
  { to: '/transactions', label: 'Transaction Explorer', icon: ListTree, end: false },
  { to: '/investigations', label: 'Investigation Workspace', icon: SearchCheck, end: false },
  { to: '/intelligence', label: 'Agent Intelligence', icon: BrainCircuit, end: false },
]

function Sidebar() {
  return (
    <aside className="hidden w-60 shrink-0 flex-col border-r bg-sidebar md:flex">
      <div className="flex h-14 items-center gap-2 border-b px-4">
        <Activity className="size-5 text-primary" />
        <span className="font-display font-semibold tracking-tight">Trace Nexus</span>
      </div>
      <nav className="flex flex-col gap-1 p-2">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              cn(
                'relative flex items-center gap-2 rounded-md px-3 py-2 text-sm text-muted-foreground hover:text-sidebar-foreground',
                isActive && 'font-medium text-sidebar-foreground',
              )
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  // One shared surface that slides to the active item.
                  <motion.span
                    layoutId="nav-active"
                    className="absolute inset-0 rounded-md border border-border-strong bg-sidebar-accent"
                    transition={spring.panel}
                  />
                )}
                <Icon className="relative size-4" />
                <span className="relative">{label}</span>
              </>
            )}
          </NavLink>
        ))}
      </nav>
    </aside>
  )
}

function MobileNav() {
  return (
    <nav className="flex gap-1 overflow-x-auto border-b px-2 py-2 md:hidden">
      {NAV.map(({ to, label, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            cn('rounded-md px-2 py-1 text-xs whitespace-nowrap', isActive && 'bg-muted font-medium')
          }
        >
          {label}
        </NavLink>
      ))}
    </nav>
  )
}

function UserMenu() {
  const session = useSession()
  const qc = useQueryClient()
  if (!session) return null
  return (
    <div className="flex items-center gap-2 text-sm">
      <span>{session.username}</span>
      <Badge
        variant="outline"
        className={cn(
          'capitalize',
          session.role === 'analyst'
            ? 'border-border-strong bg-secondary text-foreground'
            : 'border-border text-muted-foreground',
        )}
      >
        {session.role}
      </Badge>
      <Button
        size="icon-sm"
        variant="ghost"
        aria-label="Sign out"
        onClick={() => {
          clearSession()
          qc.clear()
        }}
      >
        <LogOut />
      </Button>
    </div>
  )
}

export function AppLayout() {
  const session = useSession()
  const location = useLocation()
  const reduce = usePrefersReducedMotion()
  // Every /api endpoint needs a token once PR-06 lands, so nothing renders signed out.
  if (!session) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return (
    <div className="flex min-h-svh">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b px-4 md:px-6">
          <span className="text-sm text-muted-foreground">Agents recommend. Analysts decide.</span>
          <div className="flex items-center gap-3">
            {USE_MOCKS && <Badge variant="outline">Mock data</Badge>}
            <UserMenu />
          </div>
        </header>
        <MobileNav />
        <main className="flex-1 p-4 md:p-6">
          <Suspense fallback={<Skeleton className="h-96 w-full" />}>
            <motion.div key={location.pathname} {...enter(reduce)}>
              <Outlet />
            </motion.div>
          </Suspense>
        </main>
        <footer className="border-t px-4 py-3 text-xs text-muted-foreground md:px-6">
          Powered by{' '}
          <a
            href="https://etherscan.io/apis"
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-2"
          >
            Etherscan.io APIs
          </a>
          . Public chain data only; nothing is frozen or moved automatically.
        </footer>
      </div>
    </div>
  )
}

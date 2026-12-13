import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { lazy } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router'
import { ApiError } from '@/api/errors'
import { NotFound } from '@/components/common'
import { AppLayout } from '@/components/layout/AppLayout'
import { CommandCenter } from '@/pages/command-center/CommandCenter'
import { LoginPage } from '@/pages/login/LoginPage'
import { TransactionExplorer } from '@/pages/transactions/TransactionExplorer'

// The workspace is the heaviest page; load it on first visit.
const InvestigationList = lazy(() =>
  import('@/pages/workspace/InvestigationList').then((m) => ({ default: m.InvestigationList })),
)
const InvestigationWorkspace = lazy(() =>
  import('@/pages/workspace/InvestigationWorkspace').then((m) => ({
    default: m.InvestigationWorkspace,
  })),
)

const AgentIntelligence = lazy(() =>
  import('@/pages/intelligence/AgentIntelligence').then((m) => ({ default: m.AgentIntelligence })),
)

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // 4xx won't change on retry; retry network and 5xx errors once.
      retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 1,
      refetchOnWindowFocus: false,
    },
  },
})

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        <BrowserRouter>
          <Routes>
            <Route path="login" element={<LoginPage />} />
            <Route element={<AppLayout />}>
              <Route index element={<CommandCenter />} />
              <Route path="transactions" element={<TransactionExplorer />} />
              <Route path="investigations" element={<InvestigationList />} />
              <Route path="alerts/:alertId" element={<InvestigationWorkspace />} />
              <Route path="intelligence" element={<AgentIntelligence />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </MotionConfig>
    </QueryClientProvider>
  )
}

export default App

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router'
import { ApiError } from '@/api/errors'
import { ComingSoon, NotFound } from '@/components/common'
import { AppLayout } from '@/components/layout/AppLayout'
import { CommandCenter } from '@/pages/command-center/CommandCenter'
import { TransactionExplorer } from '@/pages/transactions/TransactionExplorer'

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
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<CommandCenter />} />
            <Route path="transactions" element={<TransactionExplorer />} />
            <Route
              path="investigations"
              element={<ComingSoon title="Investigation Workspace" pr="PR-07" />}
            />
            <Route
              path="alerts/:alertId"
              element={<ComingSoon title="Investigation Workspace" pr="PR-07" />}
            />
            <Route
              path="intelligence"
              element={<ComingSoon title="Agent Intelligence" pr="PR-10" />}
            />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
